"""Explicit USB export of score-only private files. Never adds them to Git or review bundles."""
import argparse,subprocess,json,hashlib,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def validate_capture(data):
 allowed={'schema','synthetic_only','participant','consent_reference','attempt','session','device','date','alignment','assets','stop_reason','label','rows'}
 if data.get('schema')=='m4-score-capture-v2':
  allowed.add('time_basis')
  if data.get('time_basis')!='policy-start-relative;model-error=error-observed-relative':raise ValueError('unsupported time basis')
 elif data.get('schema')!='m4-score-capture-v1':raise ValueError('unexpected capture schema')
 if set(data)!=allowed:raise ValueError('unexpected capture fields')
 purposes={
  ('self','live-self-unassigned-split'):'user-self-score-consent-20261114',
  ('participant-02','live-unknown-unassigned-split'):'participant-score-consent-20261114',
  ('self','screen-static-self-unassigned-split'):'user-screen-photo-consent-20261114'}
 if purposes.get((data['participant'],data['label']))!=data['consent_reference']:raise ValueError('unsupported consent/purpose')
 if data['synthetic_only'] is not False:raise ValueError('unsupported capture purpose')
 if not isinstance(data['rows'],list) or len(data['rows'])>300:raise ValueError('capture too large')
 if not re.fullmatch(r'[a-f0-9-]{36}',data['attempt']) or data['session']!=data['attempt']:raise ValueError('invalid session')
 if data['stop_reason'] not in ('USER_STOP','PAGE_STOP','LIMIT','DELETE'):raise ValueError('invalid stop reason')
 seen=set();last=-1
 fields={'frame_id','time_ms','epoch','target','template_version','outcome','pad','cosine','gap','candidates'}
 import math
 for row in data['rows']:
  if set(row)!=fields:raise ValueError('unexpected row field (images/features prohibited)')
  for key in ('frame_id','time_ms','epoch','target','template_version','candidates'):
   if type(row[key]) is not int:raise ValueError('invalid integer field')
  if row['frame_id']<0 or row['frame_id'] in seen or row['time_ms']<last or row['candidates']<0:raise ValueError('duplicate or invalid ordering')
  seen.add(row['frame_id']);last=row['time_ms']
  if row['outcome'] not in ('MODEL_RESULT','NO_RESULT','NO_FACE','MULTIPLE_FACES','MODEL_ERROR'):raise ValueError('invalid outcome')
  if row['outcome']!='MODEL_RESULT' and any(row[k] is not None for k in ('pad','cosine','gap')):raise ValueError('no-result contains scores')
  if row['cosine'] is not None and row['candidates']<1:raise ValueError('score without candidates')
  if row['gap'] is not None and row['candidates']<2:raise ValueError('gap without second candidate')
  for key,lo,hi in [('pad',0,1),('cosine',-1,1),('gap',0,2)]:
   v=row[key]
   if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi):raise ValueError('invalid score')
 return data

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);a=p.parse_args()
 def adb(*args):return subprocess.check_output([a.adb,'-s',a.serial,*args],timeout=30)
 names=adb('exec-out','run-as','com.faceoslab','ls','files/m4-private-scores').decode().splitlines()
 dest=ROOT/'.local/private-data/m4-self-scores';dest.mkdir(parents=True,exist_ok=True)
 result=[]
 for name in names:
  if not re.fullmatch(r'[a-f0-9-]{36}\.json',name):continue
  raw=adb('exec-out','run-as','com.faceoslab','cat','files/m4-private-scores/'+name)
  data=validate_capture(json.loads(raw))
  if name!=data['attempt']+'.json':raise ValueError('attempt mismatch')
  output=dest/name
  if output.exists():
   if output.read_bytes()!=raw:raise ValueError('existing export differs; never overwrite')
  else:
   with output.open('xb') as f:f.write(raw)
  result.append({'file':name,'sha256':hashlib.sha256(raw).hexdigest()})
 print(json.dumps({'exported':len(result),'directory':str(dest),'files':result},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
