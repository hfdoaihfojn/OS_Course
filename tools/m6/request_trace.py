"""Decode the Perfetto recording; retain only the selected FaceOS request's observations."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from audit_request import analyze
from audit_trial_journal import rows
from audit_combined import require

def summarize(evidence):
    lo,hi=evidence["worker_ns"]
    intervals=evidence["worker_slices"]
    require(all(a<=b for a,b,_ in intervals) and all(x[1]<=y[0] for x,y in zip(intervals,intervals[1:])),"overlap")
    running=sum(max(0,min(b,hi)-max(a,lo)) for a,b,_ in intervals)
    require(0<running<=hi-lo,"worker CPU coverage")
    return dict(worker_wall_ms=(hi-lo)/1e6,worker_scheduled_ms=running/1e6,
                off_cpu_ms=(hi-lo-running)/1e6,matched_binder_transactions=len(evidence["binder"]),
                wake_events=len(evidence["wakes"]))

def extract(trace_path,trial,formal=False):
    from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace
    raw=trace_path.read_bytes()
    trace=Trace.FromString(raw)
    journal=rows(trial/"events.jsonl")
    audit=analyze(trial,formal)
    by_id=defaultdict(dict)
    for r in journal:
        if r.get("request",0)>0:by_id[r["request"]][r["state"]]=r
    events=[]
    boot=False
    for packet in trace.packet:
        if packet.HasField("clock_snapshot") and packet.clock_snapshot.primary_trace_clock==6:boot=True
        if not packet.HasField("ftrace_events"):continue
        bundle=packet.ftrace_events
        require(not bundle.lost_events and not bundle.error and not bundle.HasField("compact_sched"),"incomplete or compact scheduler data")
        require(bundle.ftrace_clock==0,"non-default ftrace clock requires conversion")
        for ev in bundle.event:
            events.append((ev.timestamp,bundle.cpu,ev))
    require(boot,"missing BOOTTIME clock snapshot")
    events.sort(key=lambda item:item[0])
    for rid in audit["cohort_ids"]:
        p=by_id[rid];start=p["REMOTE_RUN_START"];end=p["REMOTE_RESULT"]
        tid=start["remote_tid"];lo=start["remote_ns"];hi=end["remote_ns"]
        name=f'M6/{start["session"]}/{rid}/{start["generation"]}/pre_scrfd'
        marks=[ts for ts,_,v in events if v.pid==tid and v.HasField("print") and v.print.buf.strip().endswith("|"+name)]
        span=json.loads(p["REMOTE_STAGES"]["digest"])["pre_scrfd"]
        if marks and (len(marks)!=1 or not 0<=span[0]-marks[0]<=5_000_000):continue
        slices=[];wakes=[];opened=None;send={};received={}
        for ts,cpu,v in events:
            typ=v.WhichOneof("event")
            if typ=="sched_switch":
                sw=v.sched_switch
                if sw.prev_pid==tid and opened is not None:
                    a,c=opened
                    require(c==cpu,"migration without switch-out")
                    if ts>lo and a<hi:slices.append([a,ts,c])
                    opened=None
                if sw.next_pid==tid:opened=(ts,cpu)
            elif typ=="sched_waking" and v.sched_waking.pid==tid and lo<=ts<=hi:wakes.append([ts,cpu,v.sched_waking.target_cpu])
            elif typ=="binder_transaction" and v.pid==p["SENT"]["tid"] and p["SENT"]["sent_ns"]<=ts<=p["REMOTE_ACCEPTED"]["remote_ns"] and v.binder_transaction.to_proc==start["remote_pid"]:
                send[v.binder_transaction.debug_id]=ts
            elif typ=="binder_transaction_received" and v.pid==p["REMOTE_ACCEPTED"]["remote_tid"]:
                received[v.binder_transaction_received.debug_id]=ts
        if not slices or slices[0][0]>lo or slices[-1][1]<hi:continue
        binder=[[i,t,received[i]] for i,t in send.items() if i in received and t<=received[i]<=p["REMOTE_ACCEPTED"]["remote_ns"]]
        if len(binder)!=1:continue
        evidence=dict(trace_sha256=hashlib.sha256(raw).hexdigest(),session=start["session"],request=rid,generation=start["generation"],
                      main_pid=start["pid"],service_pid=start["remote_pid"],worker_tid=tid,worker_ns=[lo,hi],
                      queue_ns=[p["QUEUED"]["ns"],p["DISPATCH"]["ns"]],ui_ns=p["UI_APPLIED"]["ns"],
                      clock_anchor="BOOTTIME; unique Binder transaction ID between sent and accepted on matched endpoint TIDs",
                      sent_ns=p["SENT"]["sent_ns"],accepted_ns=p["REMOTE_ACCEPTED"]["remote_ns"],sender_tid=p["SENT"]["tid"],receiver_tid=p["REMOTE_ACCEPTED"]["remote_tid"],
                      marker=name if marks else None,marker_ns=marks[0] if marks else None,pre_scrfd_ns=span,worker_slices=slices,wakes=wakes,
                      binder=binder)
        evidence["summary"]=summarize(evidence)
        return evidence
    raise ValueError("no fully covered request with matching worker marker and clock")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("trace",type=Path)
    p.add_argument("trial",type=Path)
    p.add_argument("--formal",action="store_true")
    a=p.parse_args()
    print(json.dumps(extract(a.trace,a.trial,a.formal),indent=2))
