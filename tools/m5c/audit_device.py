"""Recompute bounded ledger and physical proof ordering from M5c synthetic logs."""
import json,hashlib,argparse
from pathlib import Path
TERMINALS={'RESULT','FAILED_RUN','FAILED_EXECUTOR','REJECTED','TIMEOUT','CANCELLED','CANCELLED_CLOSE','SEND_FAILED','REMOTE_ERROR','FAILED_NO_RESULT'}
def audit(rows,k):
 def need(ok,why):
  if not ok:raise ValueError(why)
 queue=set();active={};terminal=set();proof=set();closed=set();max_active=0;results=0
 need(bool(rows) and len({r['session'] for r in rows})==1,'session binding')
 for r in rows:
  state=r['state'];rid=r.get('request',0);key=(rid,r.get('slot',0),r.get('generation',0))
  if state=='QUEUED':need(rid not in queue,'duplicate enqueue');queue.add(rid)
  elif state in ('DROPPED_QUEUED','CANCELLED_QUEUED'):need(rid in queue,'unknown queued terminal');queue.remove(rid)
  elif state=='DISPATCH':
   need(rid in queue and rid not in active,'dispatch identity');need(not any(v[1]==key[1] for v in active.values()),'slot reused before physical ACK');queue.remove(rid);active[rid]=key;max_active=max(max_active,len(active))
  elif state in TERMINALS:
   need(active.get(rid)==key and rid not in terminal,'logical terminal exactly once');terminal.add(rid)
  elif state=='REMOTE_RELEASED':proof.add(key)
  elif state=='REMOTE_CLOSED':need(r['mappings']==0,'closed with mapping');closed.add((key[1],key[2]))
  elif state=='PHYSICAL_RELEASED':
   need(active.get(rid)==key and rid in terminal,'physical release identity');need(key in proof or key[1:] in closed,'no physical proof');del active[rid]
  elif state=='LOCAL_CLOSED':need((r['slot'],r['generation']) in closed,'local unmap before CLOSED')
  elif state=='REMOTE_RESULT':
   need(r['remote_pid']!=r['pid'],'not two processes');results+=1
  if 'logical_free' in r:
   need(r['logical_free']+sum(i not in terminal for i in active)==k,'logical permit conservation')
   need(r['physical_free']+len(active)==k,'physical permit conservation')
   need(r['queued']==len(queue) and r['physical']==len(active),'queue/ledger counters')
  need(len(queue)<=2 and len(active)<=k,'capacity exceeded')
 need(rows[-1]['state']=='UNBOUND' and not active and not queue,'not fully closed')
 return dict(pass_audit=True,k=k,max_physical=max_active,remote_results=results,logical_terminals=len(terminal),scope='synthetic short run; no long-term stability or recovery claim')
def audit_folder(folder):
 result={}
 for name,k in [('k1',1),('k2',2),('missing-ack',1),('close-race',2)]:
  rows=json.loads((folder/f'm5c-{name}.json').read_bytes());result[name]=audit(rows,k)
  if name in ('k1','k2'):
   for r in rows:
    if r['state']=='REMOTE_RESULT':
     i=r['request']-1;expected=hashlib.sha256(bytes((n*17+i)%256 for n in range(1024+i))).hexdigest()
     if r['digest']!=expected:raise ValueError('payload SHA mismatch')
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(audit_folder(a.folder),indent=2))
