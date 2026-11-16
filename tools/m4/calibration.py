"""Score-only calibration primitives. Synthetic runs never authorize production activation."""
import math,json,hashlib,argparse
from pathlib import Path

def _require(condition,message):
 if not condition:raise AssertionError(message)


def validate(rows):
 groups={};seen=set();attempts=set()
 for r in rows:
  _require(r['id'] not in seen, 'invalid calibration input');seen.add(r['id'])
  _require(r['split'] in ('development','calibration','test'), 'invalid calibration input')
  _require(r['consent_reference'] and r['participant'] and r['session'] and r['attempt'], 'invalid calibration input')
  for kind in ('session','source_group','attempt'):
   key=(kind,r[kind]);_require(groups.setdefault(key,r['split'])==r['split'], 'cross-split leakage')
  _require(r['kind'] in ('identity','pad'), 'invalid calibration input')
  key=(r['kind'],r['attempt']);_require(key not in attempts, 'one aggregate per attempt and task');attempts.add(key)
  _require(r['label'] in (('known','unknown') if r['kind']=='identity' else ('live','attack')), 'invalid calibration input')
  if r.get('score') is not None:
   _require(math.isfinite(r['score']) and (-1 if r['kind']=='identity' else 0)<=r['score']<=1, 'invalid calibration input')
  if r['kind']=='identity':
   _require(r['enrollment_session']!=r['session'], 'invalid calibration input')
   _require((r.get('candidates')==1 and r.get('gap') is None) or (r.get('gap') is not None and math.isfinite(r['gap']) and 0<=r['gap']<=2), 'invalid calibration input')
   _require(isinstance(r['top_correct'],bool), 'invalid calibration input')
   _require(r['label']!='unknown' or not r['top_correct'], 'invalid calibration input')

def replay_pad(sequence,temporal,live,attack):
 history=[];last=None;key=None;events=[];seen=set()
 for frame in sequence:
  time=frame['time_ms'];current=(frame['session'],frame['target'],frame['frame_id'])
  _require(isinstance(time,int) and time>=0, 'invalid calibration input')
  if last is not None:_require(time>last, 'nonmonotonic PAD samples')
  frame_key=(frame['session'],frame.get('epoch'),frame['frame_id']);_require(frame_key not in seen, 'duplicate supporting frame');seen.add(frame_key)
  newkey=(frame['session'],frame.get('epoch'),frame['target'],frame.get('template_version'),frame.get('config_version'))
  if key!=newkey or last is not None and time-last>min(1500,temporal['max_gap_ms']):history=[]
  key=newkey;last=time;score=frame.get('score')
  if score is not None:_require(math.isfinite(score) and 0<=score<=1, 'invalid calibration input')
  state='live' if score is not None and score>=live else 'attack' if score is not None and score<=attack else 'no_decision'
  if state=='no_decision' or history and history[-1][1]!=state:history=[]
  if state!='no_decision':history.append((time,state))
  history=[x for x in history if time-x[0]<=temporal['window_ms']][-temporal['samples']:]
  events.append(state if len(history)>=temporal['samples'] else 'no_decision')
 return {'events':events,'final':events[-1] if events else 'no_decision','ever_live': 'live' in events}

def evaluate(rows,identity_threshold,margin,live,attack,temporal=None):
 _require(-1<=identity_threshold<=1 and 0<margin<=2 and 0<=attack<live<=1, 'invalid calibration input')
 counts={}
 for r in rows:
  s=r.get('score');outcome='no_decision'
  if r['kind']=='pad' and temporal:
   _require('sequence' in r, 'temporal PAD requires an explicit sequence (empty means no observations)')
   replay=replay_pad(r['sequence'],temporal,live,attack)
   outcome='live' if replay['ever_live'] else replay['final']
  elif s is not None:
   if r['kind']=='identity':
    accept=s>=identity_threshold and (r.get('candidates')==1 and r.get('gap') is None or r.get('gap') is not None and r['gap']>=margin)
    outcome=('correct' if r['top_correct'] else 'wrong') if accept else 'rejected'
   else:outcome='live' if s>=live else 'attack' if s<=attack else 'no_decision'
  key='/'.join((r['kind'],r['label'],outcome));counts[key]=counts.get(key,0)+1
 return counts

def select(rows,candidates,min_attempts,temporal=None):
 _require(min_attempts>=1, 'invalid calibration input');validate(rows)
 calibration=[r for r in rows if r['split']=='calibration']
 for kind,labels in [('identity',['known','unknown']),('pad',['live','attack'])]:
  for label in labels:
   selected=[r for r in calibration if r['kind']==kind and r['label']==label]
   _require(len({r['attempt'] for r in selected})>=min_attempts, 'insufficient independent attempts')
   if kind=='pad' and temporal:
    _require(all('sequence' in r for r in selected), 'PAD temporal sequence missing')
    _require(any(any(f.get('score') is not None for f in r['sequence']) for r in selected), 'no usable sequence scores')
   else:_require(any(r.get('score') is not None for r in selected), 'no usable scores')
 ranked=[]
 for candidate in candidates:
  c=evaluate(calibration,**candidate,temporal=temporal)
  # Explicit lexicographic candidate ranking: unsafe accepts, failed genuine attempts, uncertainty.
  unsafe=c.get('identity/unknown/wrong',0)+c.get('identity/known/wrong',0)+c.get('pad/attack/live',0)
  failure=sum(v for k,v in c.items() if k in ('identity/known/rejected','identity/known/no_decision','pad/live/attack','pad/live/no_decision'))
  unknown=sum(v for k,v in c.items() if k.endswith('/no_decision'))
  ranked.append(((unsafe,failure,unknown),candidate,c))
 _require(ranked, 'no candidates')
 ranked.sort(key=lambda x:(x[0],json.dumps(x[1],sort_keys=True)))
 return {'candidate':ranked[0][1],'calibration_counts':ranked[0][2],'ranking':'unsafe accepts, failed genuine attempts, no-decision count; no probability guarantee','minimum_attempts':min_attempts}

def group_hashes(rows):
 return sorted({hashlib.sha256((kind+":"+r[kind]).encode()).hexdigest() for r in rows for kind in ('session','source_group','attempt')})

def statistics(rows,candidate,temporal=None):
 counts=evaluate(rows,**candidate,temporal=temporal);metrics={}
 for kind,labels in [('identity',['known','unknown']),('pad',['live','attack'])]:
  for label in labels:
   total=sum(v for k,v in counts.items() if k.startswith(kind+'/'+label+'/'))
   outcomes={k.split('/')[-1]:v for k,v in counts.items() if k.startswith(kind+'/'+label+'/')}
   metrics[kind+'/'+label]={'attempts':total,'outcomes':outcomes,'fractions':{k:v/total for k,v in outcomes.items()} if total else {}}
 return {'counts':counts,'metrics':metrics,'scope':'Independent-attempt aggregate scores; no-decision included; not frame-level or confidence-interval claim'}

def heldout(rows,frozen):
 validate(rows);test=[r for r in rows if r['split']=='test'];_require(test, 'no test attempts')
 _require(not set(group_hashes(test))&set(frozen['selection_groups']), 'heldout source overlaps selection')
 return statistics(test,frozen['candidate'],frozen.get('temporal'))

def main():
 p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--evaluate-config',type=Path);p.add_argument('--manifest',type=Path);a=p.parse_args()
 data=json.loads(a.input.read_text(encoding='utf-8'))
 manifest_sha=None
 if a.manifest:
  from score_binding import bind
  root=Path(__file__).resolve().parents[2]
  bind(json.loads(a.manifest.read_text(encoding='utf-8')),data,hashlib.sha256((root/'docs/models/model-lock.json').read_bytes()).hexdigest())
  manifest_sha=hashlib.sha256(a.manifest.read_bytes()).hexdigest()
 elif data.get('synthetic_only') is not True:raise ValueError('real scores require --manifest; consent still requires human verification')
 if a.evaluate_config:
  frozen=json.loads(a.evaluate_config.read_text())
  if data.get('synthetic_only') is not frozen.get('synthetic_only') or data.get('binding')!=frozen.get('binding'):raise ValueError('heldout provenance or model binding mismatch')
  result=heldout(data['records'],frozen);result['manifest_sha256']=manifest_sha;result['input_sha256']=hashlib.sha256(a.input.read_bytes()).hexdigest();result['config_sha256']=hashlib.sha256(a.evaluate_config.read_bytes()).hexdigest();a.output.parent.mkdir(parents=True,exist_ok=True)
  with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
  return
 _require(type(data['synthetic_only']) is bool, 'invalid calibration input')
 _require(data['valid_from_ms']<data['valid_until_ms'], 'invalid calibration input')
 t=data['temporal'];_require(t['samples']>=2 and 0<t['max_gap_ms']<=t['window_ms'], 'invalid calibration input')
 _require(all(isinstance(v,str) and v for v in data['binding'].values()), 'invalid calibration input')
 result=select(data['records'],data['candidates'],data['min_attempts'],data['temporal'])
 result['selection_groups']=group_hashes([r for r in data['records'] if r['split']!='test'])
 result.update(manifest_sha256=manifest_sha,schema=1,temporal=data['temporal'],valid_from_ms=data['valid_from_ms'],valid_until_ms=data['valid_until_ms'],data_version=data['data_version'],synthetic_only=data['synthetic_only'],binding=data['binding'],source_sha256=hashlib.sha256(a.input.read_bytes()).hexdigest(),production_approved=False)
 payload=json.dumps(result,sort_keys=True,separators=(',',':')).encode();a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('xb') as f:f.write(payload)
 print(hashlib.sha256(payload).hexdigest())
if __name__=='__main__':main()
