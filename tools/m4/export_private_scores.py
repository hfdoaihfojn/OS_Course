"""Explicit USB export of score-only private files. Never adds them to Git or review bundles."""
import argparse,subprocess,json,hashlib,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def validate_capture(data,allow_synthetic=False):
 allowed={'schema','synthetic_only','participant','consent_reference','attempt','session','device','date','alignment','assets','stop_reason','label','rows'}
 if data.get('schema')=='m4-score-capture-v2':
  allowed.add('time_basis')
  if data.get('time_basis')!='policy-start-relative;model-error=error-observed-relative':raise ValueError('unsupported time basis')
 elif data.get('schema')!='m4-score-capture-v1':raise ValueError('unexpected capture schema')
 revision=data.get('contract_revision',1)
 if revision==2:
  allowed.update(('contract_revision','file_id','camera_session','pad_history','denominator'))
  if data['schema']!='m4-score-capture-v2' or data['pad_history']!='reset-before-arm':raise ValueError('invalid revised contract')
  if data['denominator']!='admitted-frames;busy-callbacks-not-samples':raise ValueError('unknown denominator')
  for key in ('file_id','camera_session'):
   if not re.fullmatch(r'[a-f0-9-]{36}',data[key]):raise ValueError('invalid capture identifier')
 elif revision!=1:raise ValueError('unknown revision')
 if 'capture_end_ms' in data or 'end_time_basis' in data:
  allowed.update(('capture_end_ms','end_time_basis'))
  if data.get('end_time_basis')!='capture-stop-relative' or type(data.get('capture_end_ms')) is not int or data['capture_end_ms']<0:raise ValueError('invalid capture stop time')
  if any(r['time_ms']>data['capture_end_ms'] for r in data['rows']):raise ValueError('frame after capture stop')
 if set(data)!=allowed:raise ValueError('unexpected capture fields')
 purposes={
  ('self','live-self-unassigned-split'):'user-self-score-consent-20261114',
  ('participant-02','live-unknown-unassigned-split'):'participant-score-consent-20261114',
  ('self','screen-static-self-unassigned-split'):'user-screen-photo-consent-20261114'}
 if purposes.get((data['participant'],data['label']))!=data['consent_reference']:raise ValueError('unsupported consent/purpose')
 if data['synthetic_only'] is not False and not (allow_synthetic and data['synthetic_only'] is True):raise ValueError('unsupported capture purpose')
 if not isinstance(data['rows'],list) or len(data['rows'])>300:raise ValueError('capture too large')
 if not re.fullmatch(r'[a-f0-9-]{36}',data['attempt']) or data['session']!=(data['camera_session'] if revision==2 else data['attempt']):raise ValueError('invalid session')
 if data['stop_reason'] not in ('USER_STOP','PAGE_STOP','LIMIT','DELETE','WINDOW_COMPLETE'):raise ValueError('invalid stop reason')
 if data['stop_reason']=='WINDOW_COMPLETE' and (revision!=2 or data.get('capture_end_ms',-1)<15000):raise ValueError('window completion requires revision 2 and actual elapsed deadline')
 seen=set();last=-1
 fields={'frame_id','time_ms','epoch','target','template_version','outcome','pad','cosine','gap','candidates'}
 import math
 if revision==2:fields.update(('config_version','top_candidate'))
 for row in data['rows']:
  if set(row)!=fields:raise ValueError('unexpected row field (images/features prohibited)')
  for key in ('frame_id','time_ms','epoch','target','template_version','candidates'):
   if type(row[key]) is not int:raise ValueError('invalid integer field')
  if row['frame_id']<0 or row['frame_id'] in seen or row['time_ms']<last or row['candidates']<0:raise ValueError('duplicate or invalid ordering')
  seen.add(row['frame_id']);last=row['time_ms']
  if row['outcome'] not in ('MODEL_RESULT','NO_RESULT','NO_FACE','MULTIPLE_FACES','MODEL_ERROR','INPUT_ERROR','CANCELLED_AT_STOP','CANCELLED_STALE_RESULT','CANCELLED_BEFORE_RUN'):raise ValueError('invalid outcome')
  if row['outcome']!='MODEL_RESULT' and any(row[k] is not None for k in ('pad','cosine','gap')):raise ValueError('no-result contains scores')
  if revision==2:
   if row['config_version']!='unconfigured' and not re.fullmatch('[0-9a-f]{64}',row['config_version']):raise ValueError('invalid configuration version')
   if row['top_candidate'] is not None and not re.fullmatch(r'[a-f0-9-]{36}',row['top_candidate']):raise ValueError('invalid anonymous candidate')
   if (row['top_candidate'] is None)!=(row['cosine'] is None):raise ValueError('candidate score binding missing')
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
  if name!=data.get('file_id',data['attempt'])+'.json':raise ValueError('attempt mismatch')
  output=dest/name
  if output.exists():
   if output.read_bytes()!=raw:raise ValueError('existing export differs; never overwrite')
  else:
   with output.open('xb') as f:f.write(raw)
  if data.get('contract_revision')==2:
   raw_map=adb('exec-out','run-as','com.faceoslab','cat','files/m4-private-maps/'+name)
   mapping=json.loads(raw_map)
   if set(mapping)!=set(('schema','camera_session','candidates')) or mapping['schema']!='m4-candidate-map-v1' or mapping['camera_session']!=data['camera_session']:raise ValueError('invalid private mapping')
   if any(not re.fullmatch(r'[a-f0-9-]{36}',v) for pair in mapping['candidates'].items() for v in pair):raise ValueError('invalid map ids')
   if any(row['top_candidate'] is not None and row['top_candidate'] not in mapping['candidates'] for row in data['rows']):raise ValueError('missing candidate mapping')
   maps=ROOT/'.local/private-data/m4-candidate-maps';maps.mkdir(exist_ok=True)
   target=maps/name
   if target.exists() and target.read_bytes()!=raw_map:raise ValueError('mapping collision')
   if not target.exists():
    with target.open('xb') as f:f.write(raw_map)
  result.append({'file':name,'sha256':hashlib.sha256(raw).hexdigest()})
 print(json.dumps({'exported':len(result),'directory':str(dest),'files':result},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
