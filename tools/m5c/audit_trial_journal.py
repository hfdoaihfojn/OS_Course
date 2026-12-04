"""Audit the sealed experiment, independent of the logcat ledger."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from full_camera_budget import camera_rows
from audit_combined import require

def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]

def validate(events,samples,ref,records):
    combined=sorted([r["record_seq"] for r in events+samples])
    require(combined==list(range(1,records+1)), "record sequence")
    for stream in (events,samples):
        ids=[r["record_seq"] for r in stream]
        require(ids==sorted(ids),"stream order")
    require(all(r["kind"] in {"ledger","proxy"} for r in events),"error or unknown event")
    ledger=[r for r in events if r["kind"]=="ledger"]
    props=[r for r in events if r["kind"]=="proxy"]
    cam=camera_rows(ledger)
    session=ledger[0]["session"]
    require(all(r["session"]==session for r in events+samples),"session mismatch")
    states=Counter(r["state"] for r in ledger)
    def for_state(state):return [r for r in ledger if r["state"]==state]
    offers=for_state("CAMERA_OFFER")
    require(sorted(r["request"] for r in offers)==sorted(r["request"] for r in for_state("QUEUED")),"offer/queue")
    require(sorted(r["frame"] for r in props)==list(range(1,len(props)+1)),"proxy coverage")
    require(all(r["close"]=="ok" and not r["outcome"].startswith("FAILED") for r in props),"proxy close")
    require(sorted(r["frame"] for r in offers)==sorted(r["frame"] for r in props if r["outcome"]=="OFFERED"),"offer/proxy")
    results=for_state("CAMERA_RESULT")
    require(ref.get("status")=="THREE_MODELS_RAN" and len(ref)==12 and all(json.loads(r["summary"])==ref for r in results),"model outputs")
    require([r["request"] for r in results]==[r["request"] for r in samples],"application sample correspondence")
    require([r["count"] for r in samples]==list(range(1,len(samples)+1)),"sample ordinals")
    worker={r["remote_tid"] for r in for_state("REMOTE_RUN_START")}
    service={r["remote_pid"] for r in for_state("REMOTE_RUN_START")}
    require(len(worker)==1 and len(service)==1 and {r["pid"] for r in samples}==service,"worker binding")
    require(all(r["kind"]=="sample" and r["status"]=="OK" and r["record_seq"]>a["record_seq"]
                and r["begin_ms"]<=r["end_ms"] and min(r["svc_pss"],r["main_pss"])>0 and not r["low"] and r["thermal"]<3
                for a,r in zip(results,samples)),"invalid resource sample")
    for a,b in zip(samples,samples[1:]):
        require(0<=b["begin_ms"]-a["end_ms"]<=10000,"sample interval")
        require(min(a["svc_pss"],b["svc_pss"])<=365762,"consecutive over budget")
    duration=samples[-1]["end_ms"]-samples[0]["begin_ms"]
    require(duration>=45000,"sample coverage below 45s")
    return dict(camera=cam,session=session,states=dict(states),service_pid=service.pop(),proxies=len(props),
                samples=len(samples),duration_ms=duration,peak_service_kib=max(r["svc_pss"] for r in samples),
                peak_main_kib=max(r["main_pss"] for r in samples),highest_pair=max((r["svc_pss"]+r["main_pss"],r["end_ms"]-r["begin_ms"]) for r in samples),
                over_limit=[r["count"] for r in samples if r["svc_pss"]>365762],thermal_status=sorted({r["thermal"] for r in samples}))

def audit(d):
    seal=json.loads((d/"seal.json").read_bytes())
    for name in ("events.jsonl","samples.jsonl"):
        require(hashlib.sha256((d/name).read_bytes()).hexdigest()==seal["sha256"][name],"seal digest")
    result=validate(rows(d/"events.jsonl"),rows(d/"samples.jsonl"),json.loads((d/"reference.json").read_bytes()),seal["records"])
    require("OK (1 test)" in (d/"instrument.txt").read_text() and "OK (1 test)" in (d/"local.txt").read_text(),"instrumentation")
    pid=result["service_pid"]
    exits=[r for r in re.split(r"ApplicationExitInfo #\d+:",(d/"exits-after.txt").read_text()) if re.search(r"\bpid="+str(pid)+r"\b",r)]
    require(len(exits)==1 and "FORCE STOP" in exits[0] and "reason=10" in exits[0],"exit reason")
    raw=(d/"samples.txt").read_text()
    pairs=[]
    for begin,body,end in re.findall(r"BEGIN (\d+)(.*?)END (\d+)",raw,re.S):
        entries=re.findall(r"PROCESS (\S+) (\d+)\s+Pss:\s+(\d+) kB\s+Threads:\s+(\d+)\s+(\d+)",body)
        if len(entries)==2 and int(entries[1][1])==pid:
            pairs.append((sum(int(r[2]) for r in entries),int(end)-int(begin)))
    require(pairs,"external samples")
    result.update(external_pairs=len(pairs),max_external_pair=max(pairs),min_available_kib=min(map(int,re.findall(r"MemAvailable:\s*(\d+)",raw))))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    print(json.dumps(audit(p.parse_args().folder),indent=2))
