"""Single-template, presentation-based candidate comparison. Never emits an App policy.
Preassignment SHA must be pinned before capture. Hashes do not prove consent or chronology.
"""
import argparse, hashlib, itertools, json
from pathlib import Path
from collections import Counter
from export_private_scores import validate_capture
from replay_identity_capture import replay, capture_binding
from replay_pilot import sequence
from calibration import replay_pad
from presentation_ranking import rank
ROOT=Path(__file__).resolve().parents[2]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def encoded(data):return json.dumps(data,sort_keys=True,separators=(',',':')).encode()
def bound_read(base,entry,key):
 path=Path(entry[key])
 if path.is_absolute() or '..' in path.parts:raise ValueError('unsafe bundle path')
 resolved=(base/path).resolve()
 if not resolved.is_relative_to(base.resolve()):raise ValueError('bundle path escapes root')
 raw=resolved.read_bytes()
 if sha(raw)!=entry[key+'_sha256']:raise ValueError(key+' digest mismatch')
 return raw

def compare(bundle,base,plan_raw,plan_sha,pre_raw,pre_sha,*,allow_synthetic=False):
 from approved_candidates import load
 approved_raw,approved_sha=load()
 if plan_sha!=approved_sha or plan_raw!=approved_raw:raise ValueError('not the approved candidate artifact')
 if sha(plan_raw)!=plan_sha or sha(pre_raw)!=pre_sha:raise ValueError('external freeze mismatch')
 plan=json.loads(plan_raw);pre=json.loads(pre_raw)
 if plan['status']!='approved-for-calibration-comparison-only' or pre['plan_sha256']!=plan_sha or bundle['preassignment_sha256']!=pre_sha:raise ValueError('unapproved or mismatched plan')
 if plan.get('production_approved') is not False or plan.get('threshold_activation_allowed') is not False:raise ValueError('comparison only')
 synthetic=bundle['synthetic_only']
 if type(synthetic) is not bool or synthetic!=pre['synthetic_only'] or synthetic and not allow_synthetic:raise ValueError('synthetic provenance')
 if pre['split']!='calibration':raise ValueError('calibration split required')
 if pre.get('enrollment_session') is None:
  attestation=pre.get('enrollment_attestation',{})
  if attestation.get('kind')!='user-confirmation-camera-session-unrecorded' or not attestation.get('reference') or attestation.get('unchanged_template') is not True or attestation.get('registered_before_queries') is not True:raise ValueError('explicit enrollment attestation required when camera session missing')
 if not synthetic:
  dev=ROOT/'docs/evidence/m4/development-batch-20261116'
  dev_pre=json.loads((dev/'preassignment.json').read_bytes())
  dev_sessions={r['session'] for g in ('self','unknown','screen') for r in json.loads((dev/(g+'-group-check.json')).read_bytes())['files']}
  dev_sources={s['source_group'] for s in dev_pre['slots']}
  if not dev_sessions<=set(pre['excluded_sessions']) or not dev_sources<=set(pre['excluded_source_groups']):raise ValueError('development exclusion inventory incomplete')
 lock_raw=(ROOT/'docs/models/model-lock.json').read_bytes()
 if sha(lock_raw)!=plan['model_lock_sha256']:raise ValueError('approved model lock mismatch')
 approved={m['id']:m for m in json.loads(lock_raw)['models']}
 required={'m3/spec.json':'scrfd_500m_kps','m4/edgeface_xxs.json':'edgeface_xxs','m4/minifas_v2.json':'minifas_v2'}
 slots=pre['slots'];entries=bundle['entries']
 ids=[s['id'] for s in slots]
 if len(ids)!=len(set(ids)) or len(entries)!=len(slots) or {e['id'] for e in entries}!=set(ids) or len({e['id'] for e in entries})!=len(entries):raise ValueError('missing/duplicate slot')
 if Counter(s['group'] for s in slots)!=Counter(known=10,unknown=10,screen=10):raise ValueError('exactly ten presentations per group required')
 slots={s['id']:s for s in slots};loaded=[];attempts=set();sessions={};common_template=None;common_binding=None
 for entry in entries:
  slot=slots[entry['id']];group=slot['group']
  raw=bound_read(base,entry,'capture');d=validate_capture(json.loads(raw),allow_synthetic=allow_synthetic)
  mapping=json.loads(bound_read(base,entry,'mapping'));truth=json.loads(bound_read(base,entry,'truth'))
  purpose={'known':'live-self-unassigned-split','unknown':'live-unknown-unassigned-split','screen':'screen-static-self-unassigned-split'}[group]
  medium='screen_static' if group=='screen' else 'live'
  if slot['purpose']!=purpose or slot['medium']!=medium or d['label']!=purpose:raise ValueError('purpose/medium mismatch')
  for field in ('participant','consent_reference','device','date','alignment'):
   if slot[field]!=d[field]:raise ValueError('capture metadata mismatch: '+field)
  if d['synthetic_only']!=synthetic or d.get('contract_revision')!=2 or d['alignment']!='alignment-similarity-rgb112-v1':raise ValueError('capture contract mismatch')
  if d['attempt'] in attempts:raise ValueError('duplicate attempt')
  attempts.add(d['attempt'])
  if d['session'] in pre['excluded_sessions'] or slot['source_group'] in pre['excluded_source_groups']:raise ValueError('cross-split source leakage')
  if sessions.setdefault(d['session'],group)!=group:raise ValueError('groups share a camera session')
  if set(d['assets'])!=set(required):raise ValueError('active model set mismatch')
  for path,model in required.items():
   spec=d['assets'][path];a=approved[model]
   if spec['id']!=model or spec['weight_sha256']!=a['sha256'] or spec['onnx_sha256']!=a['converted_onnx_sha256']:raise ValueError('model digest mismatch')
  binding=capture_binding(d)
  if common_binding is None:common_binding=binding
  elif binding!=common_binding:raise ValueError('mixed model contracts')
  if mapping.get('schema')!='m4-candidate-map-v1' or mapping.get('camera_session')!=d['session'] or len(set(mapping['candidates'].values()))!=1:raise ValueError('single-template map required')
  template=next(iter(mapping['candidates'].values()))
  if common_template is None:common_template=template
  elif template!=common_template:raise ValueError('template changed between presentations')
  if any(r['candidates']>1 for r in d['rows']):raise ValueError('multi-candidate margin not calibrated')
  if truth['camera_session']!=d['session'] or truth['attempt']!=d['attempt']:raise ValueError('truth binding mismatch')
  expected_label='unknown' if group=='unknown' else 'known'
  if truth['label']!=expected_label or truth.get('expected_template_id')!=(None if group=='unknown' else template):raise ValueError('ground truth mismatch')
  if not pre['enrollment_reference'] or truth['enrollment_reference']!=pre['enrollment_reference'] or truth['enrollment_session']!=pre['enrollment_session'] or truth['enrollment_session']==d['session']:raise ValueError('enrollment provenance missing or reused')
  loaded.append((entry['id'],group,raw,d,mapping,truth,sha(encoded(d['assets']))))
 reports=[];summaries=[]
 for identity,live,attack in itertools.product(plan['identity_thresholds'],plan['pad_live_thresholds'],plan['pad_attack_thresholds']):
  candidate=dict(identity_threshold=identity,live=live,attack=attack)
  # Positive compatibility placeholder, unreachable for candidates<=1. Never serialized as calibrated margin.
  cfg=encoded(dict(schema=1,synthetic_only=synthetic,binding=common_binding,candidate={**candidate,'margin':1.0},temporal=plan['pad_temporal_proposed']))
  presentations=[];aggregate={g:Counter() for g in ('known','unknown','screen')}
  for slot,group,raw,d,mapping,truth,assets in loaded:
   result=replay(raw,cfg,sha(cfg),mapping,truth,plan['observation_rules_already_approved'],assets_sha256=assets,allow_synthetic=allow_synthetic)
   metrics=result['metrics']
   pad=replay_pad(sequence(d,allow_synthetic=allow_synthetic),plan['pad_temporal_proposed'],live,attack)
   # A screen depiction is an attack, not a genuine known-person success.
   if group=='screen':metrics={**metrics,'stable_correct':False}
   presentations.append(dict(attempt=d['attempt'],group=group,metrics=metrics,pad_ever_live=pad['ever_live']))
   aggregate[group].update(metrics['detailed_frame_counts'])
  reports.append(dict(candidate=candidate,presentations=presentations))
  summaries.append(dict(candidate=candidate,frame_counts_by_group={g:dict(c) for g,c in aggregate.items()},presentation_metrics=[dict(slot=loaded[i][0],group=p['group'],pad_ever_live=p['pad_ever_live'],metrics=p['metrics']) for i,p in enumerate(presentations)]))
 if len(reports)!=plan['candidate_combinations']:raise ValueError('candidate count mismatch')
 ranking=rank(reports,min_attempts_per_group=10)
 return dict(schema='m4-calibration-comparison-v1',synthetic_only=synthetic,plan_sha256=plan_sha,preassignment_sha256=pre_sha,model_lock_sha256=sha(lock_raw),source_hashes=[sha(row[2]) for row in loaded],single_template_only=True,margin_calibrated=False,enrollment_camera_session_recorded=pre.get('enrollment_session') is not None,enrollment_chronology_machine_verified=False,ranked=ranking['ranked'],candidate_frame_counts=summaries,production_approved=False,threshold_activation_allowed=False,formal_acceptance=False,limits=['Comparison only; not a loadable policy or heldout result','Enrollment provenance and consent are declared and require human audit','One enrolled identity; margin placeholder used internally is unreachable and not an estimated parameter','Incomplete attempts retained; out-of-window or inconsistent inputs reject the comparison, never silently removed'])

def main():
 p=argparse.ArgumentParser();p.add_argument('bundle',type=Path);p.add_argument('--plan',type=Path,required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--preassignment',type=Path,required=True);p.add_argument('--preassignment-sha256',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--allow-synthetic',action='store_true');a=p.parse_args()
 if a.output.exists():raise FileExistsError('never overwrite comparison')
 result=compare(json.loads(a.bundle.read_bytes()),a.bundle.parent,a.plan.read_bytes(),a.plan_sha256,a.preassignment.read_bytes(),a.preassignment_sha256,allow_synthetic=a.allow_synthetic)
 result['bundle_sha256']=sha(a.bundle.read_bytes());result['script_sha256']=sha(Path(__file__).read_bytes())
 with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
 print('Compared',len(result['ranked']),'candidates; production disabled')
if __name__=='__main__':main()
