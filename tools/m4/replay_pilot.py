"""Fixed diagnostic probes, not threshold selection or formal temporal validation."""
import json,argparse,collections,statistics
from pathlib import Path
from calibration import replay_pad
from export_private_scores import validate_capture
ROOT=Path(__file__).resolve().parents[2]
def sequence(data,allow_synthetic=False):
 validate_capture(data,allow_synthetic=allow_synthetic)
 return [dict(time_ms=r['time_ms'],session=data['session'],epoch=r['epoch'],target=r['target'],frame_id=r['frame_id'],template_version=r['template_version'],config_version=r.get('config_version','legacy-unrecorded'),score=r['pad']) for r in data['rows']]
def longest_high(seq,level,gap=1500):
 best=0;bestspan=0;run=[];prior=None
 for row in seq:
  key=(row['session'],row.get('epoch'),row['target'],row['template_version'],row.get('config_version'))
  if prior is None or key!=prior[0] or row['time_ms']-prior[1]>gap:run=[]
  if row['score'] is None or row['score']<level:run=[]
  else:
   run.append(row['time_ms']);best=max(best,len(run));bestspan=max(bestspan,run[-1]-run[0])
  prior=(key,row['time_ms'])
 return {'samples':best,'span_ms':bestspan}
def analyze(data):
 seq=sequence(data);probes=[]
 for live in (.9,.95,.99):
  for samples in (2,3):
   config=dict(samples=samples,max_gap_ms=1500,window_ms=3000)
   replay=replay_pad(seq,config,live,.2)
   probes.append(dict(live=live,attack=.2,**config,states=dict(collections.Counter(replay['events'])),ever_live=replay['ever_live'],final=replay['final']))
 gaps=[b['time_ms']-a['time_ms'] for a,b in zip(seq,seq[1:])]
 keys=[(x['session'],x.get('epoch'),x['target'],x['template_version'],x.get('config_version')) for x in seq]
 return {'time_basis':data.get('time_basis','legacy-completion-relative;approximate-only'),'purpose':data['label'],'rows':len(seq),'null_scores':sum(x['score'] is None for x in seq),'key_transitions':sum(a!=b for a,b in zip(keys,keys[1:])),'interval_ms':None if not gaps else {'min':min(gaps),'median':statistics.median(gaps),'max':max(gaps)},'high_runs':{str(t):longest_high(seq,t) for t in (.9,.95,.99)},'diagnostic_probes':probes}
def main():
 p=argparse.ArgumentParser();p.add_argument('--date',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 results=[]
 for f in (ROOT/'.local/private-data/m4-self-scores').glob('*.json'):
  data=json.loads(f.read_text(encoding='utf-8'))
  if data['date']==a.date:results.append(analyze(data))
 report={'captures':results,'threshold_selected':False,'limits':'Fixed diagnostic grid only; no ranking or activation. Per-capture time_basis is explicit. Legacy v1 uses completion time and is approximate. V2 uses policy start for normal rows and observed error time for MODEL_ERROR. Neither is an independent evaluation or proof of full platform parity.'}
 with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
