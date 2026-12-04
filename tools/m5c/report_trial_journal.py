"""Resource ranges and logcat omissions relative to the sealed stream."""
import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from audit_trial_journal import rows

def describe(folder):
    ledger=[r for r in rows(folder/"events.jsonl") if r["kind"]=="ledger"]
    samples=rows(folder/"samples.jsonl")
    logs=(folder/"events.txt").read_text()
    sealed=Counter((r["state"],r.get("request",0)) for r in ledger)
    visible=Counter()
    for line in logs.splitlines():
        if "FaceOSCameraIPC: {state=" in line:
            fields=dict(re.findall(r"(\w+)=([^,} ]+)",line))
            visible[(fields["state"],int(fields.get("request",0)))]+=1
    sample_ids={int(x) for x in re.findall(r"stage=combined count=(\d+)",logs)}
    stages=[dict(re.findall(r"(\w+)=(\S+)",line)) for line in logs.splitlines() if "stage=" in line and ("FaceOSRgb:" in line or "stage=main_" in line)]
    def stats(k):
        v=[r[k] for r in samples];n=max(1,len(v)//4)
        return [min(v),max(v),statistics.median(v[:n]),statistics.median(v[-n:])]
    external={}
    for pkg,pid,pss,threads,fd in re.findall(r"PROCESS (\S+) (\d+)\s+Pss:\s+(\d+) kB\s+Threads:\s+(\d+)\s+(\d+)",(folder/"samples.txt").read_text()):
        if pid not in {st["pid"] for st in stages}:continue
        external.setdefault(pkg,[]).append((int(pss),int(threads),int(fd)))
    return dict(sealed_samples=len(samples),log_missing_sample_ids=sorted({r["count"] for r in samples}-sample_ids),
        log_missing_events=list((sealed-visible).elements()),main_pss_min_max_firstQ_lastQ=stats("main_pss"),
        service_pss_min_max_firstQ_lastQ=stats("svc_pss"),stages={r["stage"]:r for r in stages if r["stage"]!="run_finished"},
        external_ranges={k:[[min(col),max(col)] for col in zip(*v)] for k,v in external.items()})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    print(json.dumps(describe(p.parse_args().folder),indent=2))
