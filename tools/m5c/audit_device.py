"""Recompute bounded ledger and physical proof ordering from M5c synthetic logs."""
import json,hashlib,argparse
from pathlib import Path
TERMINALS={'RESULT','FAILED_RUN','FAILED_EXECUTOR','REJECTED','TIMEOUT','CANCELLED','CANCELLED_CLOSE','SEND_FAILED','REMOTE_ERROR','FAILED_NO_RESULT'}
def audit(rows,k):
 def need(ok,why):
  if not ok:raise ValueError(why)
 queue=set();active={};terminal=set();proof=set();closed=set();max_active=0;results=0
 sent={};phase={};remote_time={};proof_time={};service_pid=None;registered=set();slot_end={}
 need(bool(rows) and len({r['session'] for r in rows})==1,'session binding')
 local_pid=rows[0].get('pid')
 need(isinstance(local_pid,int) and local_pid>0,'local PID required')
 for r in rows:
  need(r.get('pid')==local_pid,'local PID changed')
  state=r['state'];rid=r.get('request',0);key=(rid,r.get('slot',0),r.get('generation',0))
  if state.startswith('REMOTE_'):
   pid=r.get('remote_pid')
   need(isinstance(pid,int) and pid>0 and pid!=local_pid,'remote PID must differ from local PID')
   if state=='REMOTE_READY':
    need(service_pid is None,'duplicate remote ready');service_pid=pid
   else:need(pid==service_pid,'remote PID/session mismatch')
   if state!='REMOTE_READY':
    ns=r.get('remote_ns');need(isinstance(ns,int) and 0<=ns<=r['ns'],'remote event time outside receipt boundary')
    need(ns>=remote_time.get(key,0),'remote request time reversed');remote_time[key]=ns
   if state=='REMOTE_REGISTERED':
    need(rid==0 and key[1:] not in registered,'registration identity');registered.add(key[1:])
   if state in ('REMOTE_ACCEPTED','REMOTE_RUN_START','REMOTE_RESULT','REMOTE_FAILED_RUN','REMOTE_FAILED_EXECUTOR','REMOTE_REJECTED','REMOTE_RELEASED'):
    need(active.get(rid)==key and key[1:] in registered,'remote request/slot binding')
    need(key in sent and r.get('sent_ns')==sent[key] and ns>=sent[key],'send timestamp binding')
    old=phase.get(key,'SENT')
    allowed={'REMOTE_ACCEPTED':{'SENT'},'REMOTE_RUN_START':{'ACCEPTED'},'REMOTE_RESULT':{'RUN_START'},'REMOTE_FAILED_RUN':{'RUN_START'},'REMOTE_FAILED_EXECUTOR':{'ACCEPTED'},'REMOTE_REJECTED':{'SENT'},'REMOTE_RELEASED':{'RESULT','FAILED_RUN','FAILED_EXECUTOR','REJECTED'}}
    need(old in allowed[state],'invalid remote order: '+old+' -> '+state)
    phase[key]=state.removeprefix('REMOTE_')
   if state=='REMOTE_CLOSED':
    need(rid==0 and key[1:] in registered,'close identity')
    need(all(phase.get(v)=='RELEASED' for v in active.values() if v[1:]==key[1:]),'close before reader completed')
    need(ns>=slot_end.get(key[1:],0),'close time precedes completed reader')
    proof_time[('closed',)+key[1:]]=ns
  if state=='SENT':
   need(active.get(rid)==key and key not in sent,'send request binding')
   need(0<r['sent_ns']<=r['ns'],'send timestamp');sent[key]=r['sent_ns']
  if state=='QUEUED':need(rid not in queue,'duplicate enqueue');queue.add(rid)
  elif state in ('DROPPED_QUEUED','CANCELLED_QUEUED'):need(rid in queue,'unknown queued terminal');queue.remove(rid)
  elif state=='DISPATCH':
   need(rid in queue and rid not in active,'dispatch identity');need(not any(v[1]==key[1] for v in active.values()),'slot reused before physical ACK');queue.remove(rid);active[rid]=key;max_active=max(max_active,len(active))
  elif state in TERMINALS:
   need(active.get(rid)==key and rid not in terminal,'logical terminal exactly once')
   if state in {'RESULT','FAILED_RUN','FAILED_EXECUTOR','REJECTED'}:need(phase.get(key)==state,'local terminal without matching remote outcome')
   terminal.add(rid)
  elif state=='REMOTE_RELEASED':proof.add(key);proof_time[key]=r['remote_ns'];slot_end[key[1:]]=r['remote_ns']
  elif state=='REMOTE_CLOSED':need(r['mappings']==0,'closed with mapping');closed.add((key[1],key[2]))
  elif state=='PHYSICAL_RELEASED':
   need(active.get(rid)==key and rid in terminal,'physical release identity');need(key in proof or key[1:] in closed,'no physical proof');need(r['ns']>=proof_time[key if key in proof else ('closed',)+key[1:]],'physical release precedes proof time');del active[rid]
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
