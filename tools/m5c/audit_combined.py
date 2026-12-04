"""Recompute the combined resource trial from the isolated package's evidence."""
import argparse
import json
import re
from pathlib import Path
from full_camera_budget import camera

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def audit(folder):
    lines=(folder/"events.txt").read_text(encoding="utf-8").splitlines()
    result=camera(lines,expected_summary=None)
    ref=json.loads((folder/"reference.json").read_bytes())
    require(len(ref)==12 and ref["status"]=="THREE_MODELS_RAN","local reference")
    offered=set()
    proxies={}
    results=set()
    samples=[]
    states=[]
    for line in lines:
        if "FaceOSCameraIPC: " in line:
            m=re.search(r"proxy session=\S+ frame=(\d+) outcome=(\w+) close=(\w+)",line)
            if m:
                frame=int(m[1])
                require(frame not in proxies and m[3]=="ok","proxy close")
                proxies[frame]=m[2]
            if "{state=CAMERA_OFFER," in line:
                offered.add(int(re.search(r", frame=(\d+)",line)[1]))
            if "{state=CAMERA_RESULT," in line:
                require(json.loads(re.search(r", summary=(\{.*\}), session=",line)[1])==ref,"tensor digests")
                results.add(int(re.search(r", request=(\d+)",line)[1]))
        if "FaceOSCameraMem: stage=combined " in line:
            samples.append(dict(re.findall(r"(\w+)=(\S+)",line)))
        if "FaceOSRgb:" in line:
            states.append(dict(re.findall(r"(\w+)=(\S+)",line)))
    require(proxies and set(proxies)==set(range(1,max(proxies)+1)),"missing proxy")
    require(offered=={i for i,v in proxies.items() if v=="OFFERED"},"camera/offer mismatch")
    require(not any(v.startswith("FAILED") for v in proxies.values()),"conversion failure")
    require(states and states[0]["stage"]=="registered" and states[-1]["stage"]=="closed","service closure")
    require(samples and len({s["pid"] for s in states+samples})==1,"service PID")
    seq=[int(s["request"]) for s in samples]
    require(len(set(seq))==len(seq) and set(seq)<=results,"sample binding")
    pairs=[(int(s["svc_pss"])+int(s["main_pss"]),int(s["end_ms"])-int(s["begin_ms"])) for s in samples]
    require(all(dt>=0 for _,dt in pairs),"reversed pair")
    high=[n for n,s in enumerate(samples,1) if int(s["svc_pss"])>365762]
    stopped=any(i+1 in high for i in high) or any(s["low"]=="true" for s in samples)
    passed="OK (1 test)" in (folder/"instrument.txt").read_text()
    extended="sustained45" in json.loads((folder/"instrument-command.json").read_bytes())
    elapsed_ms=int(samples[-1]["end_ms"])-int(samples[0]["begin_ms"])
    if passed:
        if extended:
            require([int(r["count"]) for r in samples]==list(range(1,len(samples)+1)), "missing per-result sample")
            require(set(seq)==results, "per-result sampling coverage")
            require(elapsed_ms>=45000 and len(samples)>12,"sustained duration")
            require(all(int(row["thermal"])<3 for row in samples),"severe thermal status")
        else:require(len(samples)==12,"short sample count")
        require(not stopped,"violated frozen limits")
    external=[]
    raw=(folder/"samples.txt").read_text()
    for begin,body,end in re.findall(r"BEGIN (\d+)(.*?)END (\d+)",raw,re.S):
        processes={name:(int(pid),int(pss)) for name,pid,pss in
                   re.findall(r"PROCESS (\S+) (\d+)\s+Pss:\s+(\d+)",body)}
        svc=processes.get("com.faceoslab.diagnostic:ai")
        main=processes.get("com.faceoslab.diagnostic")
        if main and svc and svc[0]==int(states[-1]["pid"]):
            external.append((main[1]+svc[1],int(end)-int(begin),main[1],svc[1]))
    require(external,"missing paired external samples")
    workers={re.search(r"remote_tid=(\d+)",l)[1] for l in lines if "{state=REMOTE_RUN_START," in l}
    require(len(workers)==1,"multiple model workers")
    maximum=max(range(len(samples)),key=lambda i:pairs[i][0])
    return dict(duration_ms=elapsed_ms,camera=result,worker_count=len(workers),maximum_internal_pair=samples[maximum],
                max_external_pair_kib_ms_main_service=max(external),external_samples=len(external),
                lowest_sampled_memavailable_kib=min(map(int,re.findall(r"MemAvailable:\s*(\d+)",raw))),
                max_service_sample_kib=max(int(s["svc_pss"]) for s in samples),proxies=len(proxies),dropped=sum("state=DROPPED_QUEUED," in l for l in lines),
                pss_samples=len(samples),highest_pair_kib_and_elapsed_ms=max(pairs),over_limit_frames=high,
                resource_stop=stopped,service_start=states[0],service_closed=states[-1],
                instrumentation_passed=passed)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    print(json.dumps(audit(p.parse_args().folder),indent=2))
