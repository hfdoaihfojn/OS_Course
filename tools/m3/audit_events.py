import sys,re,json
from collections import defaultdict
from pathlib import Path
rows=defaultdict(list)
for line in Path(sys.argv[1]).read_text(encoding='utf-8',errors='replace').splitlines():
 m=re.search(r'session=(\S+) frameId=(\d+) requestId=(\d+) event=(\S+) ns=(\d+)',line)
 if m and m[2]!='0':rows[(m[1],m[2])].append((m[4],int(m[5]),m[3]))
terminal=lambda name:name=='APPLIED' or name.startswith(('DROPPED_','CANCELLED_','FAILED_'))
errors=[];pending=[];counts=defaultdict(int)
for key,events in rows.items():
 ends=[e for e in events if terminal(e[0])]
 if len(ends)>1:errors.append([key,'multiple terminal'])
 if not ends:pending.append(key)
 if any(e[2]!=key[1] for e in events):errors.append([key,'ID mismatch'])
 if any(a[1]>b[1] for a,b in zip(events,events[1:])):errors.append([key,'nonmonotonic'])
 if ends:counts[ends[0][0]]+=1
print(json.dumps({'frames':len(rows),'terminal_counts':dict(counts),'pending_at_capture':pending,'errors':errors,'scope':'callback-visible frames only; bounded logcat window'},indent=2))
