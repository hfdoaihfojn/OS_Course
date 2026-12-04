"""Audit a finished combined run and quantify sampled trends before allowing another run."""
import argparse
import json
import re
import statistics
from pathlib import Path
from audit_combined import audit, require
from collections import Counter

def summary(folder):
    try:
        checked=audit(folder)
        audit_error=None
    except ValueError as exc:
        checked=None
        audit_error=str(exc)
    lines=(folder/"events.txt").read_text().splitlines()
    rows=[dict(re.findall(r"(\w+)=(\S+)",line)) for line in lines if "FaceOSCameraMem: stage=" in line]
    paired=[r for r in rows if r["stage"]=="combined"]
    stages=[dict(re.findall(r"(\w+)=(\S+)",line)) for line in lines if "FaceOSRgb:" in line and "stage=" in line]
    service=int(stages[-1]["pid"])
    events=[dict(re.findall(r"(\w+)=([^,} ]+)",line.split("FaceOSCameraIPC: {",1)[1])) for line in lines if "FaceOSCameraIPC: {" in line]
    counts=Counter(r["state"] for r in events)
    def request_set(state):
        return {r.get("request") for r in events if r["state"]==state}
    def physical_chain():
        used=set()
        for r in events:
            if r["state"]!="DISPATCH":continue
            key=tuple(r[k] for k in ("session","request","slot","generation"))
            require(key not in used,"duplicate dispatch")
            used.add(key)
            related=[e for e in events if tuple(e.get(k) for k in ("session","request","slot","generation"))==key]
            path=["DISPATCH","SENT","REMOTE_ACCEPTED","REMOTE_RUN_START","REMOTE_RESULT","REMOTE_RELEASED","PHYSICAL_RELEASED"]
            obs=[e for e in related if e["state"] in path]
            require([e["state"] for e in obs]==path,"physical event order")
            require(all(int(a["ns"])<=int(b["ns"]) for a,b in zip(obs,obs[1:])),"receipt times")
            for e in obs[2:-1]:
                require(int(e["remote_pid"])==service and e["sent_ns"]==obs[1]["sent_ns"] and int(e["sent_ns"])<=int(e["remote_ns"])<=int(e["ns"]),"remote binding")
        require(len(used)==counts["PHYSICAL_RELEASED"],"physical total")
        return len(used)
    chains=physical_chain()
    proxies=[(int(m[1]),m[2]) for l in lines if (m:=re.search(r"proxy session=\S+ frame=(\d+) outcome=\S+ close=(\w+)",l))]
    inst="OK (1 test)" in (folder/"instrument.txt").read_text()
    largest=max(paired,key=lambda r:int(r["svc_pss"])+int(r["main_pss"]))
    reference=json.loads((folder/"reference.json").read_bytes())
    require(reference.get("status")=="THREE_MODELS_RAN" and len(reference)==12,"reference")
    observed=[json.loads(re.search(r", summary=(\{.*\}), session=",l)[1]) for l in lines if "{state=CAMERA_RESULT," in l]
    require(all(o==reference for o in observed),"observed tensor mismatch")
    main={r["stage"]:r for r in rows if r["stage"].startswith("main_")}
    exits=(folder/"exits-after.txt").read_text()
    exit_records=[r for r in re.split(r"ApplicationExitInfo #\d+:",exits) if re.search(r"\bpid="+str(service)+r"\b",r)]
    clean_exit=len(exit_records)==1 and "FORCE STOP" in exit_records[0] and "reason=10" in exit_records[0]
    def series(field):
        values=[int(r[field]) for r in paired]
        size=max(1,len(values)//4)
        return dict(first=values[0],peak=max(values),last=values[-1],
                    first_quarter_median=statistics.median(values[:size]),
                    last_quarter_median=statistics.median(values[-size:]))
    external=[]
    for begin,body,end in re.findall(r"BEGIN (\d+)(.*?)END (\d+)",(folder/"samples.txt").read_text(),re.S):
        for label,pid,pss,threads,fds in re.findall(
                r"PROCESS (\S+) (\d+)\s+Pss:\s+(\d+) kB\s+Threads:\s+(\d+)\s+(\d+)", body):
            if int(pid) in (int(main["main_closed"]["pid"]),service):
                external.append((label,int(pss),int(threads),int(fds)))
    ext={}
    for label in sorted({r[0] for r in external}):
        selected=[r for r in external if r[0]==label]
        ext[label]=dict(count=len(selected),peak_pss=max(r[1] for r in selected),
            thread_range=[min(r[2] for r in selected),max(r[2] for r in selected)],
            fd_range=[min(r[3] for r in selected),max(r[3] for r in selected)])
    windows=[]
    for begin,body,end in re.findall(r"BEGIN (\d+)(.*?)END (\d+)",(folder/"samples.txt").read_text(),re.S):
        pair={int(pid):int(pss) for pid,pss in re.findall(r"PROCESS \S+ (\d+)\s+Pss:\s+(\d+)",body)}
        mp=int(main["main_closed"]["pid"])
        if mp in pair and service in pair:windows.append((pair[mp]+pair[service],int(end)-int(begin)))
    return dict(audit=checked,strict_error=audit_error,instrumentation=inst,observed_states=dict(counts),
        offers_without_queue=sorted(request_set("CAMERA_OFFER")-request_set("QUEUED")),
        checked_dispatch_chains=chains,proxy_lines=len(proxies),proxy_missing=sorted(set(range(1,max(n for n,_ in proxies)+1))-{n for n,_ in proxies}),
        proxy_close_failures=sum(v!="ok" for _,v in proxies),sample_count=len(paired),elapsed_ms=int(paired[-1]["end_ms"])-int(paired[0]["begin_ms"]),
        largest_internal_pair=largest,largest_external_pair_kib_ms=max(windows),
        min_external_memavailable_kib=min(map(int,re.findall(r"MemAvailable:\s*(\d+)",(folder/"samples.txt").read_text()))),
        over_service_limit=[i for i,r in enumerate(paired,1) if int(r["svc_pss"])>365762],system_low=any(r["low"]=="true" for r in paired),
        service_loaded=next(r for r in stages if r["stage"]=="models_loaded"),service_closed=stages[-1],main_stages=main,exit_accounted_force_stop=clean_exit,
        sampled_service=series("svc_pss"),sampled_main=series("main_pss"),
        thermal_status=sorted({int(r["thermal"]) for r in paired}),external=ext,
        cleared_for_next=checked is not None and clean_exit and checked["instrumentation_passed"] and not checked["resource_stop"] and len(ext)==2)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    result=summary(parser.parse_args().folder)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["cleared_for_next"] else 1)
