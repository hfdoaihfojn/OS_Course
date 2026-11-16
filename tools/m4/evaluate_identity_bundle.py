"""Independent-set offline evaluation CLI. Private inputs, aggregate report; never activates policy."""
import argparse,json,hashlib
from pathlib import Path
from audit_dataset import audit
from calibration import group_hashes
from replay_identity_capture import replay
ROOT=Path(__file__).resolve().parents[2]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def evaluate_bundle(bundle, manifest, raw_config, base, lock_sha):
 lock_raw=(ROOT/'docs/models/model-lock.json').read_bytes()
 if sha(lock_raw)!=lock_sha:raise ValueError('approved model-lock digest mismatch')
 approved={x['id']:x for x in json.loads(lock_raw)['models']}
 config=json.loads(raw_config)
 frozen=bundle.get('evaluation_freeze')
 expected=dict(config_sha256=bundle['config_sha256'],rules=bundle['rules'],manifest_sha256=sha(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()))
 if frozen!=expected:raise ValueError('evaluation freeze differs from rules/config/manifest')
 if config.get('schema')!=1 or sha(raw_config)!=bundle['config_sha256']:raise ValueError('frozen calibration artifact required')
 if not isinstance(config.get('selection_groups'),list):raise ValueError('missing selection groups')
 checked=audit(manifest,lock_sha)
 if manifest.get('schema')!=2 or not checked['structural_pass']:raise ValueError('invalid independent manifest')
 if config.get('synthetic_only') is not manifest['synthetic_only']:raise ValueError('provenance mismatch')
 queries=[r for r in manifest['records'] if r['purpose']=='identity' and r['split']=='test']
 if not queries:raise ValueError('no independent identity attempts')
 if len({q['attempt'] for q in queries})!=len(queries):raise ValueError('duplicate presentation in identity denominator')
 if set(group_hashes(queries)) & set(config['selection_groups']):raise ValueError('selection/test group overlap')
 entries=bundle['entries']
 if len({e['id'] for e in entries})!=len(entries) or {e['id'] for e in entries}!={r['id'] for r in queries}:raise ValueError('missing/duplicate/extra attempts')
 by_id={r['id']:r for r in queries};reports=[]
 for entry in entries:
  def read(kind):
   path=Path(entry[kind])
   if path.is_absolute() or '..' in path.parts:raise ValueError('unsafe bundle path')
   resolved=(base/path).resolve()
   if not resolved.is_relative_to(base.resolve()):raise ValueError('bundle path escapes root')
   raw=resolved.read_bytes()
   if sha(raw)!=entry[kind+'_sha256']:raise ValueError(kind+' digest mismatch')
   return raw
  raw=read('capture');capture=json.loads(raw);mapping=json.loads(read('mapping'));truth=json.loads(read('truth'));q=by_id[entry['id']]
  for k in ('session','attempt','participant','consent_reference'):
   if capture[k]!=q[k]:raise ValueError('manifest/capture '+k+' mismatch')
  for field,source in [('device','device'),('date','date'),('contract','alignment')]:
   if q[field]!=capture[source]:raise ValueError('capture metadata mismatch: '+field)
  if q['medium']!='live' or capture['label'] not in ('live-self-unassigned-split','live-unknown-unassigned-split'):raise ValueError('identity query requires live presentation')
  expected_label={'enrolled':'known','unknown':'unknown'}.get(q['label'])
  if expected_label is not None:
   if truth['label']!=expected_label:raise ValueError('truth/manifest label mismatch')
  else:
   if q['label'] not in ('no_face','quality_reject','error') or not truth.get('ground_truth_reference'):raise ValueError('no-result requires explicit truth reference')
   if any(row['cosine'] is not None for row in capture['rows']):raise ValueError('no-result manifest contains identity scores')
  enrolled={r['participant'] for r in manifest['records'] if r['split']=='enrollment'}
  if (truth['label']=='known')!=(q['participant'] in enrolled):raise ValueError('truth/enrollment membership mismatch')
  if capture['synthetic_only'] is not manifest['synthetic_only']:raise ValueError('capture provenance mismatch')
  required={'m3/spec.json':'scrfd_500m_kps','m4/edgeface_xxs.json':'edgeface_xxs','m4/minifas_v2.json':'minifas_v2'}
  if set(capture['assets'])!=set(required):raise ValueError('unexpected active model set')
  for path,model in required.items():
   spec=capture['assets'][path];entry_lock=approved[model]
   if spec.get('id')!=model or spec.get('weight_sha256')!=entry_lock['sha256'] or spec.get('onnx_sha256')!=entry_lock['converted_onnx_sha256']:raise ValueError('capture contradicts approved model lock: '+model)
  assets=sha(json.dumps(capture['assets'],sort_keys=True,separators=(',',':')).encode())
  result=replay(raw,raw_config,bundle['config_sha256'],mapping,truth,bundle['rules'],assets_sha256=assets,allow_synthetic=manifest['synthetic_only'])
  reports.append(dict(label=truth['label'],source_sha256=sha(raw),metrics=result['metrics']))
 grouped={label:dict(attempts=sum(x['label']==label for x in reports),ever_wrong_accept_attempts=sum(x['label']==label and x['metrics']['ever_wrong_accept'] for x in reports),stable_correct_attempts=sum(x['label']==label and x['metrics']['stable_correct'] for x in reports),truncated_attempts=sum(x['label']==label and x['metrics']['truncated'] for x in reports),stable_unknown_rejection_attempts=sum(x['label']==label and x['metrics']['stable_unknown_rejection'] for x in reports)) for label in ('known','unknown')}
 return dict(by_truth=grouped,synthetic_only=manifest['synthetic_only'],attempts=len(reports),ever_wrong_accept_attempts=sum(x['metrics']['ever_wrong_accept'] for x in reports),stable_correct_attempts=sum(x['metrics']['stable_correct'] for x in reports),results=reports,config_sha256=sha(raw_config),rules=bundle['rules'],rules_sha256=sha(json.dumps(bundle['rules'],sort_keys=True).encode()),missing_manifest_coverage=checked['missing_coverage'],production_activation=False,formal_acceptance=False,limits='Offline heldout replay, not device acceptance. Preassignment, consent, sample adequacy and online parity require separate evidence; unknown stable rejection is not counted as stable correct identity.')
def main():
 p=argparse.ArgumentParser();p.add_argument('bundle',type=Path);p.add_argument('--manifest',required=True,type=Path);p.add_argument('--config',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--freeze-sha256',required=True);a=p.parse_args()
 bundle=json.loads(a.bundle.read_text(encoding='utf-8'));mraw=a.manifest.read_bytes()
 if sha(json.dumps(bundle['evaluation_freeze'],sort_keys=True,separators=(',',':')).encode())!=a.freeze_sha256:raise ValueError('externally pinned evaluation freeze mismatch')
 if sha(mraw)!=bundle['manifest_sha256']:raise ValueError('manifest digest mismatch')
 report=evaluate_bundle(bundle,json.loads(mraw),a.config.read_bytes(),a.bundle.parent,sha((ROOT/'docs/models/model-lock.json').read_bytes()))
 report.update(bundle_sha256=sha(a.bundle.read_bytes()),manifest_sha256=sha(mraw))
 a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main()
