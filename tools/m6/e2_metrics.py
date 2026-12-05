"""Recompute matched camera workloads, keeping local and Binder timings distinct."""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from window_metrics import distribution, require, rows
from audit_request import analyze
from audit_wall_preflight import geometry


def report(d, *, queue_experiment=False, thread_experiment=False):
    config=json.loads((d/"condition.json").read_bytes())
    freeze=(d.parent/"freeze.json").read_bytes()
    require(hashlib.sha256(freeze).hexdigest()==config["freeze"],"freeze SHA")
    remote=config["execution"]=="remote"
    condition=[config["source"],config["execution"]]
    if thread_experiment:condition.extend([config["intra"],config["tracking"]])
    if queue_experiment:condition.extend([config["queue"],config["policy"]])
    require(condition==json.loads(freeze)["order"][int(d.name[-2:])-1],"order")
    if remote:
        analyze(d,True)  # existing physical proof and camera audit
    seal=json.loads((d/"seal.json").read_bytes())
    for f in ("events.jsonl","samples.jsonl"):
        require(hashlib.sha256((d/f).read_bytes()).hexdigest()==seal["sha256"][f],"sealed file")
    events=rows(d/"events.jsonl")
    samples=rows(d/"samples.jsonl")
    require(sorted(r["record_seq"] for r in events+samples)==list(range(1,seal["records"]+1)),"journal sequence")
    require(len({r["session"] for r in events+samples})==1,"session")
    proxies={r["frame"]:r for r in events if r["kind"]=="proxy"}
    require(len(proxies)==sum(r["kind"]=="proxy" for r in events) and sorted(proxies)==list(range(1,len(proxies)+1)),"proxy IDs")
    for p in proxies.values():
        geometry(p)
        require((p["raw_w"],p["raw_h"],p["rotation"],p["close"])==(640,480,0,"ok") and p["crop"]==[0,0,640,480],"camera")
    ledger=[r for r in events if r["kind"]=="ledger"]
    start=next(r["ns"] for r in ledger if r["state"]=="UI_APPLIED")+2_000_000_000
    end=start+5_000_000_000
    require(next(r["ns"] for r in ledger if r["state"]=="CLOSING")>=end,"window coverage")
    groups=defaultdict(dict)
    for r in ledger:
        if "logical_free" in r:
            require(r["logical_free"]+r["running"]==r["physical_free"]+r["physical"]==1 and 0<=r["queued"]<=2,"permits")
        if r.get("request",0)>0:
            g=groups[r["request"]]
            require(r["state"] not in g,"duplicate request stage")
            g[r["state"]]=r
    stages=defaultdict(list)
    ids=[]
    observed=set()
    ref=json.loads((d.parent/"reference.json").read_bytes())
    for rid,g in groups.items():
        offer=g["CAMERA_OFFER"]
        frame=offer["frame"]; p=proxies[frame]
        require(frame not in observed and p["outcome"]=="OFFERED" and offer["camera_session"]==p["camera_session"] and offer["epoch"]==p["epoch"],"frame binding")
        observed.add(frame)
        if queue_experiment and "DROPPED_NEW" in g:
            require(set(g)=={"DROPPED_NEW","CAMERA_OFFER"} and config["policy"]=="new","rejected input used")
            continue
        require("QUEUED" in g,"offer/queue")
        if "DISPATCH" not in g:
            require(sum(s in g for s in ("DROPPED_QUEUED","CANCELLED_QUEUED"))==1,"queue disposition")
            continue
        dispatch=g["DISPATCH"]; release=g["PHYSICAL_RELEASED"]
        terminal=[g[s] for s in ("RESULT","TIMEOUT","CANCELLED_CLOSE","FAILED_RUN","FAILED_EXECUTOR","CANCELLED") if s in g]
        require(len(terminal)==1 and dispatch["ns"]<=terminal[0]["ns"]<=release["ns"] and (release["slot"],release["generation"])==(dispatch["slot"],dispatch["generation"]),"terminal and release")
        work=g["REMOTE_RUN_START" if remote else "LOCAL_RUN_START"]
        result=g["REMOTE_RESULT" if remote else "LOCAL_RESULT"]
        value=result["digest" if remote else "summary"]
        require(value=="NO_FACE" if config["source"]=="wall" else json.loads(value)==ref,"model reference")
        clock="remote_ns" if remote else "ns"
        spans=json.loads(g["REMOTE_STAGES" if remote else "LOCAL_STAGES"]["digest"])
        models={k for k in spans if k.startswith("ort_")}
        expect={"ort_scrfd_500m_kps"}
        if config["source"]=="combined":expect.update(("ort_minifas_v2","ort_edgeface_xxs"))
        require(models==expect and all(work[clock]<=a<=b<=result[clock] for a,b in spans.values()),"worker stages")
        require(release["ns"]>=result[clock],"work completed before reuse")
        if "UI_APPLIED" not in g:continue
        ui=g["UI_APPLIED"];require(ui["frame"]==frame and ui["epoch"]==offer["epoch"] and ui["camera_session"]==offer["camera_session"],"UI binding")
        if not start<=ui["ns"]<end:continue
        ids.append(rid)
        pair={"callback_to_ui":(p["callback_ns"],ui["ns"]),"conversion":(offer["convert_start"],offer["convert_end"]),"queue":(g["QUEUED"]["ns"],dispatch["ns"]),"worker":(work[clock],result[clock]),"application_to_ui":(g["CAMERA_RESULT"]["ns"],ui["ns"]),**spans}
        if remote:
            sent=g["SENT"]; hdr=g["REMOTE_STAGES"]
            pair.update(shared_write=(sent["write_start_ns"],sent["sent_ns"]),submit_to_accept=(sent["sent_ns"],g["REMOTE_ACCEPTED"]["remote_ns"]),shared_read=(hdr["read_start_ns"],hdr["read_end_ns"]),callback_delivery=(result[clock],result["ns"]),release_ack=(g["REMOTE_RELEASED"]["remote_ns"],release["ns"]))
        for name,(a,b) in pair.items():
            require(b>=a,"negative interval");stages[name].append((b-a)/1e6)
    require(observed=={i for i,p in proxies.items() if p["outcome"]=="OFFERED"} and ids,"coverage")
    proc_names=["main_proc","service_proc"] if remote else ["main_proc"]
    valid=[r for r in samples if start<=r["ns"]<end and all("cpu_pct" in r[n] for n in proc_names)]
    require(len(valid)>=3,"resource coverage")
    require(all(not r["low"] and r["thermal"]<3 for r in samples),"system stop")
    main_pid=ledger[0]["pid"]
    require(all(r["main_proc"]["pid"]==main_pid for r in valid),"sample PID")
    if remote:
        service_pid=next(r["remote_pid"] for r in ledger if r["state"]=="REMOTE_READY")
        require(service_pid!=main_pid and all(r["service_proc"]["pid"]==service_pid for r in valid),"service PID")
    else:
        require(all(not r["service_proc"] for r in samples) and not any(r["state"].startswith("REMOTE_") for r in ledger),"unexpected service")
    for name in proc_names:
        require(len({r[name]["start_ticks"] for r in valid})==1,"process restarted")
    require(any(r["state"]=="UNBOUND" for r in ledger),"close confirmation")
    resources={n:{k:distribution([r[n][k] for r in valid]) for k in ("cpu_pct","pss_kib","fd","threads")} for n in proc_names}
    totals={k:distribution([sum(r[n][k] for n in proc_names) for r in valid]) for k in ("cpu_pct","pss_kib")}
    if remote:totals["pair_skew_ms"]=distribution([abs(r["service_proc"]["cpu_ns"]-r["main_proc"]["cpu_ns"])/1e6 for r in valid])
    counts=Counter(r["state"] for r in ledger)
    fps={k:sum(r["state"]==k and start<=r["ns"]<end for r in ledger)/5 for k in ("CAMERA_OFFER","CAMERA_RESULT","UI_APPLIED")}
    return dict(condition=config,window_ns=[start,end],ui_ids=ids,ms={k:distribution(v) for k,v in stages.items()},resources=resources,totals=totals,fps=fps,counts=counts,proxies=len(proxies))
if __name__=="__main__":
    print(json.dumps(report(Path(sys.argv[1])),indent=2))
