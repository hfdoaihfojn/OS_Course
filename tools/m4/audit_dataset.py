"""Metadata-only preflight, never fits or activates thresholds. Consent references need human verification."""
import argparse,hashlib,json,datetime
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
FIELDS={'id','participant','session','attempt','source_group','split','purpose','label','medium','consent_reference','device','date','contract'}
LABELS={'identity':{'enrolled','unknown','no_face','quality_reject','error'},'pad':{'bona_fide','attack','no_face','quality_reject','error'}}
def audit(data,lock_sha):
 errors=[];rows=data.get('records',[])
 if data.get('schema') not in (1,2) or type(data.get('synthetic_only')) is not bool:errors.append('invalid schema or synthetic flag')
 if data.get('model_lock_sha256')!=lock_sha:errors.append('model lock mismatch')
 if not isinstance(rows,list):return {'structural_pass':False,'errors':errors+['records must be a list'],'threshold_activation_allowed':False}
 seen=set();groups={};counts=Counter();participants=set();attempts=set()
 for n,r in enumerate(rows):
  if not isinstance(r,dict) or set(r)!=FIELDS or any(not isinstance(v,str) or not v.strip() for v in r.values()):errors.append(f'row {n}: missing/unknown/empty field');continue
  if r['id'] in seen:errors.append(f'row {n}: duplicate record')
  seen.add(r['id']);participants.add(r['participant']);attempts.add(r['attempt'])
  if r['split'] not in ({'enrollment','development','calibration','test'} if data.get('schema')==2 else {'enrollment','development','test'}) or r['purpose'] not in LABELS or r['label'] not in LABELS.get(r['purpose'],set()):errors.append(f'row {n}: invalid split/purpose/label')
  if r['split']=='enrollment' and (r['purpose']!='identity' or r['label']!='enrolled'):errors.append(f'row {n}: invalid enrollment record')
  try:datetime.date.fromisoformat(r['date'])
  except ValueError:errors.append(f'row {n}: invalid date')
  if r['purpose']=='identity' and r['medium']!='live':errors.append(f'row {n}: identity evaluation requires live presentation')
  if r['label']=='attack' and r['medium'] not in {'print','screen_static','screen_video'}:errors.append(f'row {n}: attack medium missing')
  if r['label'] in {'enrolled','unknown','bona_fide'} and r['medium']!='live':errors.append(f'row {n}: live label has non-live medium')
  for kind in ['session','source_group','attempt']:
   key=(kind,r[kind]);prior=groups.setdefault(key,r['split'])
   if prior!=r['split']:errors.append(f'row {n}: {kind} leaks across splits')
  counts[(r['split'],r['purpose'],r['label'])]+=1
 enrolled={r.get('participant') for r in rows if isinstance(r,dict) and r.get('split')=='enrollment'}
 for n,r in enumerate(rows):
  if not isinstance(r,dict) or set(r)!=FIELDS:continue
  if r['purpose']=='identity' and r['split']!='enrollment':
   if r['label']=='enrolled' and r['participant'] not in enrolled:errors.append(f'row {n}: known query without enrollment')
   if r['label']=='unknown' and r['participant'] in enrolled:errors.append(f'row {n}: unknown is enrolled')
 gaps=[]
 for split in (['development','calibration','test'] if data.get('schema')==2 else ['development','test']):
  for purpose,labels in [('identity',['enrolled','unknown']),('pad',['bona_fide','attack'])]:
   for label in labels:
    if not counts[(split,purpose,label)]:gaps.append(f'{split}/{purpose}/{label}')
 contracts={r.get('contract') for r in rows if isinstance(r,dict)}
 if len(contracts)>1:errors.append('mixed preprocessing/policy contracts; split into separate manifests')
 return {'structural_pass':not errors,'errors':errors,'missing_coverage':gaps,'records':len(rows),'participants':len(participants),'independent_attempt_ids':len(attempts),'counts':{'/'.join(k):v for k,v in counts.items()},'synthetic_only':data.get('synthetic_only'),'threshold_activation_allowed':False,'limits':'Metadata checks only: consent not independently verified, no sample size adequacy or accuracy guarantee, no thresholds generated; no-result rows retained.'}
def main():
 p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 sha=hashlib.sha256((ROOT/'docs/models/model-lock.json').read_bytes()).hexdigest();result=audit(json.loads(a.manifest.read_text(encoding='utf-8')),sha)
 result.update(input_sha256=hashlib.sha256(a.manifest.read_bytes()).hexdigest(),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['structural_pass'] else 1)
if __name__=='__main__':main()
