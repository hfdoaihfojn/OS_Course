"""Score-only calibration primitives. Synthetic runs never authorize production activation."""
import math,json,hashlib,argparse
from pathlib import Path

def validate(rows):
 groups={};seen=set();attempts=set()
 for r in rows:
  assert r['id'] not in seen;seen.add(r['id'])
  assert r['split'] in ('development','calibration','test')
  assert r['consent_reference'] and r['participant'] and r['session'] and r['attempt']
  for kind in ('session','source_group','attempt'):
   key=(kind,r[kind]);assert groups.setdefault(key,r['split'])==r['split'],'cross-split leakage'
  assert r['kind'] in ('identity','pad')
  key=(r['kind'],r['attempt']);assert key not in attempts,'one aggregate per attempt and task';attempts.add(key)
  assert r['label'] in (('known','unknown') if r['kind']=='identity' else ('live','attack'))
  if r.get('score') is not None:
   assert math.isfinite(r['score']) and (-1 if r['kind']=='identity' else 0)<=r['score']<=1
  if r['kind']=='identity':
   assert r['enrollment_session']!=r['session']
   assert math.isfinite(r.get('gap',0)) and 0<=r.get('gap',0)<=2
   assert isinstance(r['top_correct'],bool)
   assert r['label']!='unknown' or not r['top_correct']

def evaluate(rows,identity_threshold,margin,live,attack):
 assert -1<=identity_threshold<=1 and 0<margin<=2 and 0<=attack<live<=1
 counts={}
 for r in rows:
  s=r.get('score');outcome='no_decision'
  if s is not None:
   if r['kind']=='identity':
    accept=s>=identity_threshold and r['gap']>=margin
    outcome=('correct' if r['top_correct'] else 'wrong') if accept else 'rejected'
   else:outcome='live' if s>=live else 'attack' if s<=attack else 'no_decision'
  key='/'.join((r['kind'],r['label'],outcome));counts[key]=counts.get(key,0)+1
 return counts

def select(rows,candidates,min_attempts):
 assert min_attempts>=1;validate(rows)
 calibration=[r for r in rows if r['split']=='calibration']
 for kind,labels in [('identity',['known','unknown']),('pad',['live','attack'])]:
  for label in labels:
   selected=[r for r in calibration if r['kind']==kind and r['label']==label]
   assert len({r['attempt'] for r in selected})>=min_attempts,'insufficient independent attempts'
   assert any(r.get('score') is not None for r in selected),'no usable scores'
 ranked=[]
 for candidate in candidates:
  c=evaluate(calibration,**candidate)
  # Explicit lexicographic candidate ranking: unsafe accepts, failed genuine attempts, uncertainty.
  unsafe=c.get('identity/unknown/wrong',0)+c.get('identity/known/wrong',0)+c.get('pad/attack/live',0)
  failure=sum(v for k,v in c.items() if k in ('identity/known/rejected','identity/known/no_decision','pad/live/attack','pad/live/no_decision'))
  unknown=sum(v for k,v in c.items() if k.endswith('/no_decision'))
  ranked.append(((unsafe,failure,unknown),candidate,c))
 assert ranked,'no candidates'
 ranked.sort(key=lambda x:(x[0],json.dumps(x[1],sort_keys=True)))
 return {'candidate':ranked[0][1],'calibration_counts':ranked[0][2],'ranking':'unsafe accepts, failed genuine attempts, no-decision count; no probability guarantee','minimum_attempts':min_attempts}

def main():
 p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 data=json.loads(a.input.read_text(encoding='utf-8'));assert type(data['synthetic_only']) is bool
 assert data['valid_from_ms']<data['valid_until_ms']
 t=data['temporal'];assert t['samples']>=2 and 0<t['max_gap_ms']<=t['window_ms']
 assert all(isinstance(v,str) and v for v in data['binding'].values())
 result=select(data['records'],data['candidates'],data['min_attempts'])
 result.update(schema=1,temporal=data['temporal'],valid_from_ms=data['valid_from_ms'],valid_until_ms=data['valid_until_ms'],data_version=data['data_version'],synthetic_only=data['synthetic_only'],binding=data['binding'],source_sha256=hashlib.sha256(a.input.read_bytes()).hexdigest(),production_approved=False)
 payload=json.dumps(result,sort_keys=True,separators=(',',':')).encode();a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('xb') as f:f.write(payload)
 print(hashlib.sha256(payload).hexdigest())
if __name__=='__main__':main()
