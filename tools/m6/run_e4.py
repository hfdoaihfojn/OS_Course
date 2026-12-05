"""Four balanced measurements followed by two independently identified trace trials."""
import argparse
import json
import time
import uuid
from pathlib import Path
from run_e2 import ROOT, run, write, sha, require
from e2_metrics import report as matched
from window_metrics import rows, distribution

BATCH=ROOT/"docs/evidence/m6/e4-abba-v1"
ORDER=[("combined","remote",n,tracking) for tracking,arms in [(False,[1,2,2,1]),(True,[1,2])] for n in arms]


def start_trace(cmd,d):
    token="faceos-e4-"+uuid.uuid4().hex
    cfg="/data/misc/perfetto-configs/"+token+".pbtxt"
    path="/data/misc/perfetto-traces/"+token+".pftrace"
    cmd("push",Path(__file__).with_name("request.pbtxt"),cfg)
    cmd("shell","perfetto","--background-wait","--txt","-c",cfg,"-o",path,save=d/"perfetto-start.txt")
    return cfg,path,time.monotonic()


def save_trace(cmd,d,ticket):
    cfg,path,began=ticket
    time.sleep(max(0,21-(time.monotonic()-began)))
    raw=ROOT/".local/m6-e6-raw"/Path(path).name
    raw.parent.mkdir(parents=True,exist_ok=True)
    cmd("exec-out","cat",path,save=raw)
    write(d/"trace-source.json",dict(file=raw.name,sha=sha(raw.read_bytes())))
    cmd("shell","rm","-f",path,cfg)


def metrics(d):
    v=matched(d,thread_experiment=True)
    cfg=v["condition"]
    session=rows(d/"events.jsonl")[0]["session"]
    events=rows(d/"events.jsonl")
    snaps=rows(d/"resources.jsonl")
    service=next(e["remote_pid"] for e in events if e.get("state")=="REMOTE_READY")
    require(all(r["session"]==session and r["intra"]==cfg["intra"] and r["inter"]==1 and r["pid"]==service for r in snaps),"service arm")
    require([r["stage"] for r in snaps]==["registered","models_loaded"]+["run_finished"]*v["counts"]["DISPATCH"]+["closed"],"service lifecycle")
    spans=[]
    sums={}
    for r in events:
        if r.get("state")!="REMOTE_STAGES":continue
        phases=json.loads(r["digest"])
        model=[(a,b,k) for k,(a,b) in phases.items() if k.startswith("ort_")]
        require(len(model)==3 and all(a<b for a,b,k in model),"three ORT runs")
        spans.extend((a,b,r["remote_tid"]) for a,b,k in model)
        sums[r["request"]]=sum(b-a for a,b,k in model)/1e6
    spans.sort()
    require(len(spans)==3*v["counts"]["DISPATCH"] and len({s[2] for s in spans})==1 and all(a[1]<=b[0] for a,b in zip(spans,spans[1:])),"overlapping model runs")
    v["ort_sum_ms"]=distribution([sums[r] for r in v["ui_ids"]])
    v["model_runs"]=len(spans)
    observed=rows(d/"samples.jsonl")
    identity=next(r["service_proc"]["start_ticks"] for r in observed if "start_ticks" in r["service_proc"])
    post=json.loads((d/"post.json").read_bytes())
    require([p["requested_offset_ms"] for p in post]==[0,2000,5000] and all(p["pid"]==service and p["start_ticks"]==identity and p["pss_kib"]>0 for p in post),"same PID delayed PSS")
    return v


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb");p.add_argument("--wall-ready",action="store_true",required=True)
    p.add_argument("--resume-first-export",action="store_true")
    args=p.parse_args()
    run(args.adb,out=BATCH,order=ORDER,summarize=metrics,e4=True,resume_export=args.resume_first_export)
