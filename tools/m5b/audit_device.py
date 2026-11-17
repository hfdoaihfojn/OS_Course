"""Independent audit of recorded synthetic M5b test fixtures; no device access."""
import argparse,json,hashlib
from pathlib import Path

def audit_boundary(rows):
 def require(ok,why):
  if not ok:raise ValueError('boundary: '+why)
 def events(rid,state):return [x for x in rows if x['request']==rid and x['state']==state]
 registration=[x for x in rows if x['state']=='REGISTERED']
 require(len(registration)==1,'one accepted registration')
 reg=registration[0];gen=reg['generation']
 rejected=[x for x in rows if x['state'] in ('REGISTER_REJECTED','REGISTER_REJECTED_RELEASED')]
 require(len(rejected)==1 and rejected[0]['event_ns']<reg['event_ns'] and rejected[0]['mappings']==0,'capacity mismatch must reject before mapping')
 require(len(events(1,'STALE_SLOT'))==1 and events(1,'STALE_SLOT')[0]['generation']!=gen,'old generation rejection')
 for rid,label in [(2,'overflow dimensions'),(3,'unknown format'),(4,'over capacity')]:
  no=events(rid,'REJECTED');rel=events(rid,'RELEASED')
  require(len(no)==1 and len(rel)==1 and no[0]['event_ns']<=rel[0]['event_ns'],'rejection/idle release '+label)
  require(no[0]['generation']==gen and rel[0]['generation']==gen,'generation '+label)
 for rid in [1,2,3,4,6]:require(not any(x['request']==rid and x['state'] in ('ACCEPTED','READING','RESULT') for x in rows),'invalid request accepted '+str(rid))
 for rid in [1,6]:require(not events(rid,'RELEASED'),'invalid request freed active or stale slot '+str(rid))
 active=events(5,'READING');release=events(5,'RELEASED');busy=[x for x in rows if x['request']==6 and x['state'] in ('BUSY','NOT_ACCEPTED')]
 require(len(active)==1 and len(release)==1 and len(busy)==1,'active read/busy/release count')
 require(active[0]['event_ns']<=busy[0]['event_ns']<=release[0]['event_ns'],'busy must occur during physical read')
 require(all(x['generation']==gen for x in active+release+busy),'busy generation binding')
 closed=[x for x in rows if x['state']=='CLOSED' and x['generation']==gen]
 require(bool(closed) and all(x['mappings']==0 and x['event_ns']>=release[0]['event_ns'] for x in closed),'close only after physical release')
 return dict(capacity_mismatch=True,overflow=True,unknown_format=True,stale_generation=True,busy_no_release=True)

def audit(folder):
 def read(n):return json.loads((folder/n).read_text(encoding='utf-8'))
 def require(ok,why):
  if not ok:raise ValueError(why)
 boundary=audit_boundary(read('m5b-boundary.json'))
 rows=read('m5b-roundtrip.json');results=[r for r in rows if r['state']=='RESULT'];closed=[r for r in rows if r['state']=='CLOSED']
 require(len(results)==80 and len(closed)==20,'fixture count')
 sizes=[1,31*17,16*8*4,65536]
 for r in results:
  rid=r['request'];cycle=(rid-1)//4;size=sizes[(rid-1)%4]
  expected=hashlib.sha256(bytes((i*17+cycle)&255 for i in range(size))).hexdigest()
  require(r['digest']==expected,'digest '+str(rid))
  sent=next(x for x in rows if x['state']=='SENT' and x['request']==rid)
  accepted=next(x for x in rows if x['state']=='ACCEPTED' and x['request']==rid)
  release=[x for x in rows if x['state']=='RELEASED' and x['request']==rid]
  require(len(release)==1 and release[0]['generation']==r['generation'],'release identity')
  require(sent['sent_ns']==accepted['sent_ns']==r['sent_ns'],'sent timestamp')
  require(sent['pid']!=r['pid'],'two real processes')
  require(r['event_ns']<=release[0]['event_ns'],'physical finish ordering')
  later=[x for x in rows if x['state']=='SENT' and x['request']==rid+1 and x['generation']==r['generation']]
  require(not later or release[0]['event_ns']<=later[0]['sent_ns'],'reuse before release')
 require(all(x['mappings']==0 for x in closed),'service mappings not closed')
 require(closed[-1]['fd_count']<=closed[0]['fd_count']+2,'FD growth')
 for filename,terminal in [('m5b-timeout.json','TIMEOUT'),('m5b-cancel.json','CANCELLED_LOGICAL')]:
  rs=read(filename);t=next(x for x in rs if x['state']==terminal);rel=next(x for x in rs if x['state']=='RELEASED' and x['request']==t['request']);cl=next(x for x in rs if x['state']=='CLOSED' and x['generation']==t['generation'])
  require(t['event_ns']<rel['event_ns']<=cl['event_ns'],'quarantine ordering')
  require(rs[-1]['state']=='UNBOUND' and rs[-1]['mappings']==0,'client cleanup')
 rs=read('m5b-timeout.json');require(not any(x['state']=='RELEASED' and x['request']==2 for x in rs),'missing ACK not injected');require(any(x['state']=='CLOSED' and x['generation']==2 for x in rs),'no final close proof')
 proto=read('m5a-protocol-test.json')['events']
 for x in proto:
  if x['state']=='ACCEPTED':require(x['sent_ns']==next(y['sent_ns'] for y in proto if y['state']=='SENT' and y['id']==x['id']),'M5a SENT mismatch')
 return dict(pass_audit=True,boundary=boundary,synthetic_results=len(results),registrations_closed=len(closed),client_pid=next(x['pid'] for x in rows if x['state']=='SENT'),service_pid=results[0]['pid'],worker_tids=sorted(set(x['tid'] for x in results)),service_fd_samples=[x['fd_count'] for x in closed],scope='split runs; not combined pass or long-term leak proof')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(audit(a.folder),indent=2))
