"""Reconstruct FIFO, admission, freshness and request disposition from sealed K90 trials."""
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from pathlib import Path
import json
import sys

from e2_metrics import report as paired_report
from window_metrics import distribution, require, rows


def queue_witness(events, capacity, policy, start, end):
    require((capacity,policy) in {(1,"old"),(2,"old"),(2,"new")} and end>start,"queue configuration")
    pending=deque()
    since=start
    area=0
    peak=0
    evicted=False
    last=0
    for r in events:
        if "logical_free" not in r:continue
        ns=r["ns"]
        require(ns>=last,"queue clock")
        last=ns
        bound=min(end,max(start,ns))
        if bound>since:
            area+=(bound-since)*len(pending)
            peak=max(peak,len(pending))
            since=bound
        name=r["state"];rid=r["request"]
        if evicted:require(name=="QUEUED","replacement missing")
        evicted=False
        if name=="QUEUED":
            require(len(pending)<capacity and rid not in pending,"overflow or duplicate")
            pending.append(rid)
        elif name=="DROPPED_NEW":
            require(policy=="new" and len(pending)==capacity and rid not in pending,"new admission policy")
        elif name in ("DROPPED_QUEUED","DISPATCH","CANCELLED_QUEUED"):
            if name=="DROPPED_QUEUED":
                require(policy=="old" and len(pending)==capacity,"old eviction policy")
                evicted=True
            require(bool(pending) and pending.popleft()==rid,"FIFO identity")
        require(len(pending)==r["queued"],"queue depth")
    require(not pending and not evicted and since==end,"queue closure/coverage")
    return dict(time_mean=area/(end-start),max=peak)


def report(folder):
    v=paired_report(folder,queue_experiment=True)
    cfg=v["condition"];start,end=v["window_ns"]
    raw=rows(folder/"events.jsonl")
    ledger=[r for r in raw if r["kind"]=="ledger"]
    settings=[r for r in ledger if r["state"]=="QUEUE_CONFIG"]
    require(len(settings)==1 and (settings[0]["capacity"],settings[0]["drop_new"])==(cfg["queue"],cfg["policy"]=="new"),"observed settings")
    v["queue_depth"]=queue_witness(ledger,cfg["queue"],cfg["policy"],start,end)
    times=sorted(r["callback_ns"] for r in raw if r["kind"]=="proxy")
    by_id=defaultdict(dict)
    for r in ledger:
        if r.get("request",0)>0:by_id[r["request"]][r["state"]]=r
    counts=Counter(); disposition=Counter();fresh=[];old_wait=[];drop_age=[];queue_wait=[]
    for rid,g in by_id.items():
        offer=g["CAMERA_OFFER"]
        if start<=offer["ns"]<end:
            outcomes=[s for s in ("DROPPED_QUEUED","DROPPED_NEW","CANCELLED_QUEUED","RESULT","TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","FAILED_NO_RESULT","CANCELLED_CLOSE","CANCELLED") if s in g]
            require(len(outcomes)==1,"offer disposition")
            disposition[outcomes[0]]+=1
        for s,r in g.items():
            if start<=r["ns"]<end:counts[s]+=1
        for s in ("DROPPED_NEW","DROPPED_QUEUED"):
            if s in g and start<=g[s]["ns"]<end:
                drop_age.append((g[s]["ns"]-offer["callback_ns"])/1e6)
                if s=="DROPPED_QUEUED":old_wait.append((g[s]["ns"]-g["QUEUED"]["ns"])/1e6)
        if "DISPATCH" in g and start<=g["DISPATCH"]["ns"]<end:
            queue_wait.append((g["DISPATCH"]["ns"]-g["QUEUED"]["ns"])/1e6)
        if rid in v["ui_ids"]:
            idx=bisect_right(times,g["UI_APPLIED"]["ns"])-1
            require(idx>=0 and times[idx]>=offer["callback_ns"],"freshness binding")
            fresh.append((times[idx]-offer["callback_ns"])/1e6)
    require(sum(disposition.values())==counts["CAMERA_OFFER"],"window denominator")
    v.update(window_counts=counts,offer_cohort=disposition,latest_source_gap_ms=distribution(fresh),
             dispatched_wait_ms=distribution(queue_wait),evicted_wait_ms=distribution(old_wait),dropped_source_age_ms=distribution(drop_age))
    samples=[r for r in rows(folder/"samples.jsonl") if start<=r["ns"]<end]
    v["min_available_bytes"]=min(r["available"] for r in samples)
    v["max_thermal"]=max(r["thermal"] for r in samples)
    return v


if __name__=="__main__":
    print(json.dumps(report(Path(sys.argv[1])),indent=2))
