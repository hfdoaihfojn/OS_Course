"""Audit callback-visible events; never infer resource closure from logcat alone."""
import argparse,json,re
from collections import defaultdict
from pathlib import Path
PATTERN=re.compile(r"session=(\S+) frameId=(\d+) requestId=(\S+) event=(\S+) ns=(\d+)")
ORDER=['CALLBACK','CONVERTED','SUBMITTED','RUN_START','PREPROCESS_START','RESIZE_START','RESIZE_END','PAD_START','PAD_END','CHW_START','CHW_END','PREPROCESS_END','ORT_START','ORT_END','POSTPROCESS_END','M4_PAD_START','M4_PAD_END','M4_EMBED_START','M4_EMBED_END','RUN_END','APPLIED']
PAIRS=[('M4_PAD_START','M4_PAD_END'),('M4_EMBED_START','M4_EMBED_END'),('RUN_START','RUN_END'),('PREPROCESS_START','PREPROCESS_END'),('ORT_START','ORT_END'),('RESIZE_START','RESIZE_END'),('PAD_START','PAD_END'),('CHW_START','CHW_END')]
def terminal(name):return name=='APPLIED' or name.startswith(('DROPPED_','CANCELLED_','FAILED_'))
def audit(text,require_closed=False):
 timeline=defaultdict(list)
 rows=defaultdict(list);sessions=defaultdict(list);errors=[];pending=[];partial=[];aborted=[];counts=defaultdict(int)
 for line in text.splitlines():
  m=PATTERN.search(line)
  if m:
   session,frame,request,name,ns=m.groups();event=(name,int(ns),request)
   generation=re.search(r' generation=(\d+)',line)
   timeline[session].append((int(ns),frame,name,int(generation.group(1)) if generation else None))
   (sessions[session] if frame=='0' else rows[(session,frame)]).append(event)
 for key,events in rows.items():
  names=[e[0] for e in events];ends=[n for n in names if terminal(n)]
  if names.count('CALLBACK')==0:partial.append([key,'capture starts mid-frame'])
  if names.count('CALLBACK')>1:errors.append([key,'duplicate callback'])
  if len(ends)>1:errors.append([key,'multiple terminal'])
  if not ends:pending.append(key)
  if ends and names[-1]!=ends[-1]:errors.append([key,'event after terminal'])
  if any(e[2] not in (key[1],'-') for e in events):errors.append([key,'ID mismatch'])
  if any(e[2]=='-' and e[0] in ('SUBMITTED','RUN_START','APPLIED') for e in events):errors.append([key,'missing submitted request ID'])
  if any(a[1]>b[1] for a,b in zip(events,events[1:])):errors.append([key,'nonmonotonic'])
  stages=[ORDER.index(n) for n in names if n in ORDER]
  if any(a>=b for a,b in zip(stages,stages[1:])):errors.append([key,'illegal order or duplicate stage'])
  for name in names:
   if name not in ORDER and not terminal(name):errors.append([key,'unknown event '+name])
  if 'RUN_START' in names and 'SUBMITTED' not in names and 'CALLBACK' in names:errors.append([key,'run without submission'])
  if 'SUBMITTED' in names and 'CONVERTED' not in names and 'CALLBACK' in names:errors.append([key,'submission without conversion'])
  if 'APPLIED' in names and not all(n in names for n in ('CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END')):errors.append([key,'apply missing prerequisite'])
  for start,end in PAIRS:
   if end in names and start not in names:errors.append([key,'end without start '+end])
   if start in names and end not in names:
    if ends and ends[-1].startswith('FAILED_'):aborted.append([key,start,ends[-1]])
    elif ends:errors.append([key,'unpaired completed stage '+start])
  if ends:counts[ends[-1]]+=1
 # Merge worker/main logs by monotonic event timestamp (Logcat publication can interleave).
 # Legacy captures have no explicit generation: only recorded lifecycle invalidations are provable.
 generation_coverage={}
 for session,stream in timeline.items():
  active=None;destroyed=False;started=False;epoch=0;callbacks={}
  start_in_capture=any(e[1]=='0' and e[2]=='START' for e in stream)
  generation_coverage[session]='explicit' if all(e[3] is not None for e in stream) else 'legacy lifecycle only'
  for ns,frame,name,gen in sorted(stream,key=lambda e:e[0]):
   if frame=='0':
    if name=='START':
     if destroyed or active is True:errors.append([session,'illegal START after destroy or duplicate start'])
     active=True;started=True
    elif name=='STOP':
     if destroyed or active is False or (require_closed and active is None):errors.append([session,'illegal STOP without active START'])
     active=False;epoch+=1
    elif name=='DESTROY':
     if destroyed or active is True:errors.append([session,'illegal DESTROY while started or duplicate destroy'])
     destroyed=True;active=False;epoch+=1
    elif name=='INVALIDATED':
     if destroyed:errors.append([session,'INVALIDATED after DESTROY'])
     epoch+=1
   elif name=='CALLBACK':
    if not started and (require_closed or start_in_capture):errors.append([(session,frame),'CALLBACK before first START'])
    callbacks[frame]=(epoch,gen,active is not False and not destroyed)
   elif name=='APPLIED':
    captured=callbacks.get(frame)
    if destroyed or active is not True:errors.append([(session,frame),'apply outside active session'])
    if captured is None or not captured[2] or captured[0]!=epoch or (captured[1] is not None and gen!=captured[1]):
     errors.append([(session,frame),'apply from stale or missing generation'])
 boundaries={s:{'start_seen':any(e[0]=='START' for e in ev),'destroy_seen':any(e[0]=='DESTROY' for e in ev)} for s,ev in sessions.items()}
 for s,_ in rows:boundaries.setdefault(s,{'start_seen':False,'destroy_seen':False})
 incomplete=[s for s,b in boundaries.items() if not b['start_seen'] or not b['destroy_seen']]
 return {'generation_coverage':generation_coverage,'frames':len(rows),'terminal_counts':dict(counts),'pending_at_capture':pending,'partial_frames':partial,'errors':errors,'aborted_stage_pairs':aborted,'session_boundaries':boundaries,'incomplete_sessions':incomplete,'pass':not errors and (not require_closed or not(pending or partial or incomplete)),'scope':'callback-visible frames in bounded Logcat capture; open/aborted stages retained; does not prove memory/FD release or long-run stability'}
def main():
 p=argparse.ArgumentParser();p.add_argument('log');p.add_argument('--require-closed',action='store_true');args=p.parse_args();result=audit(Path(args.log).read_text(encoding='utf-8',errors='replace'),args.require_closed);print(json.dumps(result,indent=2));raise SystemExit(0 if result['pass'] else 1)
if __name__=='__main__':main()
