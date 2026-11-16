"""Hash-bound development diagnostics. No fitting, activation, or private-map output."""
import argparse, hashlib, json, statistics
from pathlib import Path
from collections import Counter
from replay_pilot import analyze
from export_private_scores import validate_capture
ROOT=Path(__file__).resolve().parents[2]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def describe(values):
 return dict(n=len(values),minimum=min(values),median=statistics.median(values),maximum=max(values)) if values else dict(n=0,minimum=None,median=None,maximum=None)
def diagnose(evidence, private):
 pre_raw=(evidence/'preassignment.json').read_bytes();pre=json.loads(pre_raw)
 lock_raw=(ROOT/'docs/models/model-lock.json').read_bytes()
 if sha(lock_raw)!=pre['model_lock_sha256']:raise ValueError('approved lock changed')
 approved={m['id']:m for m in json.loads(lock_raw)['models']}
 required={'m3/spec.json':'scrfd_500m_kps','m4/edgeface_xxs.json':'edgeface_xxs','m4/minifas_v2.json':'minifas_v2'}
 groups={};seen=set();slots={s['slot']:s for s in pre['slots']}
 for group in ('self','unknown','screen'):
  check=json.loads((evidence/(group+'-group-check.json')).read_bytes())
  if check['preassignment_sha256']!=sha(pre_raw):raise ValueError('preassignment mismatch')
  attempts=[];all_rows=[]
  for item in check['files']:
   name=item['file'];path=(private/name).resolve()
   if Path(name).name!=name or not path.is_relative_to(private.resolve()):raise ValueError('unsafe capture path')
   raw=path.read_bytes()
   if sha(raw)!=item['sha256']:raise ValueError('capture digest mismatch')
   d=validate_capture(json.loads(raw));slot=slots[item['slot']]
   if item['slot'] in seen or d['label']!=slot['capture_label'] or d['participant']!=slot['participant']:raise ValueError('duplicate or wrong slot')
   seen.add(item['slot'])
   if d['attempt']!=item['attempt'] or d['session']!=item['session']:raise ValueError('attempt/session mismatch')
   if set(d['assets'])!=set(required):raise ValueError('model set mismatch')
   for key,model in required.items():
    spec=d['assets'][key];m=approved[model]
    if spec['id']!=model or spec['weight_sha256']!=m['sha256'] or spec['onnx_sha256']!=m['converted_onnx_sha256']:raise ValueError('model digest mismatch')
   rows=d['rows'];all_rows.extend(rows)
   attempts.append(dict(slot=item['slot'],capture_sha256=sha(raw),outcomes=dict(Counter(r['outcome'] for r in rows)),pad=describe([r['pad'] for r in rows if r['pad'] is not None]),cosine=describe([r['cosine'] for r in rows if r['cosine'] is not None]),diagnostics=analyze(d)))
  probes=[]
  for i in range(6):
   first=attempts[0]['diagnostics']['diagnostic_probes'][i]
   probes.append({**{k:first[k] for k in ('live','attack','samples','max_gap_ms','window_ms')},'ever_live_attempts':sum(a['diagnostics']['diagnostic_probes'][i]['ever_live'] for a in attempts),'attempts':len(attempts)})
  groups[group]=dict(attempts=len(attempts),rows=len(all_rows),outcomes=dict(Counter(r['outcome'] for r in all_rows)),pad=describe([r['pad'] for r in all_rows if r['pad'] is not None]),cosine=describe([r['cosine'] for r in all_rows if r['cosine'] is not None]),candidate_counts=dict(Counter(r['candidates'] for r in all_rows)),fixed_pad_probes=probes,per_attempt=attempts)
 if seen!=set(slots):raise ValueError('missing preassigned attempts')
 return dict(preassignment_sha256=sha(pre_raw),model_lock_sha256=sha(lock_raw),groups=groups,threshold_selected=False,production_activation=False,formal_acceptance=False,limits=['Development only; frame distributions are descriptive, not independent sample statistics','Fixed probes inherited from replay_pilot.py, not selected or calibrated','Two participants, one enrolled template and one screen photo; no multi-identity margin or population generalization','Null/cancelled/no-face rows retained; no-decision resets PAD history','No registration-session evidence or approved configuration inferred from scores'])
def main():
 p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--private',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 result=diagnose(a.evidence,a.private);result['script_sha256']=sha(Path(__file__).read_bytes())
 with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
 print(json.dumps({k:{x:v[x] for x in ('attempts','rows','pad','cosine','fixed_pad_probes')} for k,v in result['groups'].items()},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
