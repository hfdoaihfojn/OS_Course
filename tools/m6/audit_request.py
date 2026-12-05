"""Request-level M6 measurements; terminal counts cover the full drained trial."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from window_metrics import measure, distribution
from audit_combined import require
from audit_device import audit
from audit_trial_journal import rows

MODELS=["scrfd_500m_kps","minifas_v2","edgeface_xxs"]

def stages(phases):
    worker=phases["REMOTE_RUN_START"]
    result=phases["REMOTE_RESULT"]
    header=phases["REMOTE_STAGES"]
    require(all((r["slot"],r["generation"],r["remote_tid"])==
                (worker["slot"],worker["generation"],worker["remote_tid"]) for r in [header,result]),"stage binding")
    data=json.loads(header["digest"])
    summary=phases["CAMERA_RESULT"]["summary"]
    status=json.loads(summary)["status"] if summary.startswith("{") else summary
    require(status in {"THREE_MODELS_RAN","NO_FACE","MULTIPLE_FACES","POOR_GEOMETRY","SMALL_FACE"},"unknown model status")
    expected=["pre_scrfd","ort_"+MODELS[0],"decode_scrfd"]
    if status=="THREE_MODELS_RAN":expected+=["pre_pad","ort_"+MODELS[1],"pre_edge","ort_"+MODELS[2]]
    require(set(data)==set(expected),"unexecuted or missing stages")
    prev=worker["remote_ns"]
    for key in expected:
        a,b=data[key]
        require(type(a) is int and type(b) is int and prev<=a<=b<=header["remote_ns"]<=result["remote_ns"],"ordered spans")
        prev=b
    return data

def analyze(d,formal=False):
    seal=json.loads((d/"seal.json").read_bytes())
    for name in ("events.jsonl","samples.jsonl"):
        require(hashlib.sha256((d/name).read_bytes()).hexdigest()==seal["sha256"][name],"seal")
    events=rows(d/"events.jsonl")
    samples=rows(d/"samples.jsonl")
    require(sorted(r["record_seq"] for r in events+samples)==list(range(1,1+seal["records"])),"record sequence")
    require(len({r["session"] for r in events+samples})==1,"session")
    proxies=[r for r in events if formal and r["kind"]=="proxy"]
    if formal:events=[r for r in events if r["kind"]!="proxy"]
    require(all(r["kind"]=="ledger" for r in events),"event kind")
    audit(events,1)
    grouped=defaultdict(dict)
    for r in events:
        if r.get("request",0)>0:
            ps=grouped[r["request"]]
            require(r["state"] not in ps,"duplicate event")
            ps[r["state"]]=r
    start=next(r["ns"] for r in events if r["state"]=="REMOTE_REGISTERED")
    end=next(r["ns"] for r in events if r["state"]=="CLOSING")
    if formal:
        cfg=json.loads((d/"condition.json").read_bytes())
        require(cfg["mode"] in {"regular","monitor","trace"} and cfg["source"] in {"wall","combined"},"condition")
        start=next(r["ns"] for r in events if r["state"]=="UI_APPLIED")+2_000_000_000
        require(end>=start+5_000_000_000,"truncated window")
        frozen_bytes=(d.parent/"freeze.json").read_bytes()
        frozen=json.loads(frozen_bytes)
        require(cfg["freeze"]==hashlib.sha256(frozen_bytes).hexdigest() and
                type(cfg.get("rotation")) is int and cfg["rotation"]==frozen["rotation"],"frozen camera binding")
        end=start+5_000_000_000
    metrics=measure(events,start,end)
    cohort={}
    model_n=defaultdict(list)
    for rid,p in grouped.items():
        if "CAMERA_RESULT" not in p:continue
        spans=stages(p)
        offer=p["CAMERA_OFFER"]
        res=p["CAMERA_RESULT"]
        require(all(res[k]==offer[k] for k in ("camera_session","epoch","frame")),"frame binding")
        if "UI_APPLIED" not in p:
            require(res["ns"]>=end,"application result missing UI witness before close")
            continue
        ui=p["UI_APPLIED"]
        require(res["ns"]<=ui["ns"] and all(ui[k]==res[k] for k in ("slot","generation","camera_session","epoch","frame")),"ui binding")
        if not start<=ui["ns"]<end:continue
        dispatch=p["DISPATCH"]
        work=p["REMOTE_RUN_START"]["remote_ns"]
        done=p["REMOTE_RESULT"]["remote_ns"]
        # start at queue admission; CAMERA_OFFER is logged separately after the copy.
        points=[p["QUEUED"]["ns"],dispatch["ns"],work,done,res["ns"],ui["ns"]]
        require(points==sorted(points),"cohort chronology")
        names=["queue","dispatch_to_worker","worker","return_to_application","application_to_ui"]
        parts=dict(zip(names,[(b-a)/1e6 for a,b in zip(points,points[1:])]))
        parts["admission_to_ui"]=(points[-1]-points[0])/1e6
        cohort[rid]=parts
        for name,(a,b) in spans.items():model_n[name].append((b-a)/1e6)
    require(bool(cohort),"empty displayed cohort for synthetic test")
    remote=next(r["remote_pid"] for r in events if r["state"]=="REMOTE_READY")
    valid=[]
    previous={}
    for r in samples:
        require(r["kind"]=="sample" and r["logical_free"]+r["running"]==1 and r["physical_free"]+r["physical"]==1 and 0<=r["queued"]<=2,"snapshot conservation")
        a,b=r["main_proc"],r["service_proc"]
        require(a["pid"]==events[0]["pid"] and (not b or b["pid"]==remote),"resource PID")
        for proc in (a,b):
            if "ticks" not in proc:continue
            pid=proc["pid"]
            old=previous.get(pid)
            if old is not None and old["start_ticks"]==proc["start_ticks"]:
                dt=proc["cpu_ns"]-old["cpu_ns"]
                require(proc["hz"]==old["hz"] and proc["hz"]>0 and dt>0,"CPU interval")
                pct=(proc["ticks"]-old["ticks"])*1e11/(dt*proc["hz"])
                require(pct>=0 and abs(pct-proc["cpu_pct"])<1e-6,"CPU ticks/percentage")
            previous[pid]=proc
        if all("cpu_pct" in x for x in (a,b)):valid.append(r)
    require(len(valid)>=3,"paired CPU")
    extra={}
    if formal:
        from formal_window import camera_metrics
        extra["camera"]=camera_metrics(events,proxies,samples,grouped,set(cohort),start,end,cfg["source"],cfg["rotation"])
    return dict(**extra,session=events[0]["session"],window=metrics,ui_fps=len(cohort)*1e9/(end-start),
                cohort_ids=list(cohort),clock="elapsedRealtime/BOOTTIME",paired_stages_ms={k:distribution([v[k] for v in cohort.values()]) for k in next(iter(cohort.values()))},
                model_phases_ms={k:distribution(v) for k,v in model_n.items()},paired_cpu_samples=len(valid),
                main_cpu=distribution([r["main_proc"]["cpu_pct"] for r in valid]),service_cpu=distribution([r["service_proc"]["cpu_pct"] for r in valid]),
                sample_pair_span_ms=distribution([(r["service_proc"]["end_ns"]-r["main_proc"]["begin_ns"])/1e6 for r in valid]))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("trial",type=Path)
    p.add_argument("--formal",action="store_true")
    args=p.parse_args()
    print(json.dumps(analyze(args.trial,args.formal),indent=2))
