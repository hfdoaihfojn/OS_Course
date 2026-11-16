"""Offline integrity audit; emits only anonymous aggregate diagnostics, never fits thresholds."""
import argparse,json,hashlib,collections
from pathlib import Path
from export_private_scores import validate_capture
ROOT=Path(__file__).resolve().parents[2]
def audit(directory):
 counts=collections.Counter();files=0;identities=0;attempts=set()
 for path in sorted(directory.glob('*.json')):
  data=validate_capture(json.loads(path.read_text(encoding='utf-8')))
  if path.name!=data.get('file_id',data['attempt'])+'.json' or data['attempt'] in attempts:raise ValueError('duplicate or misnamed attempt')
  attempts.add(data['attempt']);files+=1
  for asset in ('m3/spec.json','m4/edgeface_xxs.json','m4/minifas_v2.json'):
   approved=json.loads((ROOT/'.local/m3/assets'/asset).read_text(encoding='utf-8'))
   if data['assets'].get(asset)!=approved:raise ValueError('model/preprocessing spec differs: '+asset)
  if data['alignment']!='alignment-similarity-rgb112-v1':raise ValueError('alignment mismatch')
  counts['stop/'+data['stop_reason']]+=1
  counts['purpose/'+data['label']]+=1
  for row in data['rows']:
   counts['outcome/'+row['outcome']]+=1
   identities+=row['cosine'] is not None
 return {'files':files,'counts':dict(counts),'identity_score_rows':identities,'threshold_fit_performed':False,'readiness':'not ready: captures remain unassigned to splits; independent evaluation and sample adequacy not established','scope':'Integrity only. Rows are correlated frames, not independent trials. No private identifiers or score values emitted.'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--directory',type=Path,default=ROOT/'.local/private-data/m4-self-scores');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 report=audit(a.directory);a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
