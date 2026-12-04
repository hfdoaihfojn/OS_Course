"""M6 preparation: offline measurements over a sealed K=1 combined trial."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"m5c"))
from audit_trial_journal import audit, rows
from audit_combined import require
from report_trial_journal import describe

# Durations use the end event to decide membership in the observation window.
STAGES = {
    "queue": ("QUEUED","ns","DISPATCH","ns"),
    "worker_elapsed": ("REMOTE_RUN_START","remote_ns","REMOTE_RESULT","remote_ns"),
    "callback_transport": ("REMOTE_RESULT","remote_ns","REMOTE_RESULT","ns"),
    "offer_to_application": ("CAMERA_OFFER","ns","CAMERA_RESULT","ns"),
    "dispatch_to_physical_release": ("DISPATCH","ns","PHYSICAL_RELEASED","ns"),
}

def distribution(values):
    ordered=sorted(values)
    n=len(ordered)
    return dict(n=n,mean=statistics.fmean(ordered) if n else None,
                p50=ordered[math.ceil(n*.5)-1] if n else None,
                p95=ordered[math.ceil(n*.95)-1] if n else None)

def measure(events,start_ns,end_ns):
    require(end_ns>start_ns,"nonpositive window")
    by_request=defaultdict(dict)
    counts=Counter()
    counts_all=Counter()
    for r in events:
        if r["kind"]!="ledger": continue
        state=r["state"]
        counts_all[state]+=1
        if start_ns<=r["ns"]<end_ns: counts[state]+=1
        if r.get("request",0)>0:
            phases=by_request[(r["session"],r["request"])]
            require(state not in phases,"duplicate request stage")
            phases[state]=r
    durations={}
    for name,(first,clock1,last,clock2) in STAGES.items():
        values=[]
        for phases in by_request.values():
            if last not in phases: continue
            end=phases[last][clock2]
            require(first in phases and phases[first][clock1]<=end,"invalid "+name)
            if start_ns<=end<end_ns: values.append((end-phases[first][clock1])/1e6)
        durations[name]=distribution(values)
    return dict(window_ns=[start_ns,end_ns],stage_ms=durations,whole_trial_counts=dict(counts_all),
                window_counts=dict(counts),application_fps=counts["CAMERA_RESULT"]*1e9/(end_ns-start_ns),
                offered_fps=counts["CAMERA_OFFER"]*1e9/(end_ns-start_ns),
                applied_without_display_witness=counts["CAMERA_RESULT"])

def load(folder):
    base=folder.parent
    pins=json.loads((base/"SHA256SUMS.json").read_bytes())
    def verify(p):
        require(sha256(p.read_bytes()).hexdigest()==pins[p.relative_to(base).as_posix()],"source SHA "+p.name)
    for p in (base/"build-binding.json",base/"protocol.md",*(base/name for name in pins if Path(name).parent.name==folder.name)): verify(p)
    checked=audit(folder)
    require((folder/"instrument-exit.txt").read_text().strip()=="0","instrument exit")
    build=json.loads((base/"build-binding.json").read_bytes())
    source=json.loads((folder/"source.json").read_bytes())
    require(source["head"]==build["source"] and source["model_lock"]==build["model_lock"],"source binding")
    installed=json.loads((folder/"com.faceoslab.diagnostic.json").read_bytes())
    require(installed["installed_sha"]==installed["host_sha"]==build["apks"]["app-cameraLab.apk"],"APK binding")
    samples=rows(folder/"samples.jsonl")
    window=measure(rows(folder/"events.jsonl"),samples[0]["begin_ms"]*10**6,samples[-1]["end_ms"]*10**6)
    resources=describe(folder)
    return dict(schema="m6-preflight-v1",scope="archived camera / synthetic model K1",source=source,apk=installed["host_sha"],
                protocol_sha=pins["protocol.md"],page_size=int((folder/"page.txt").read_text()),session=checked["session"],
                resources={k:checked[k] for k in ("peak_main_kib","peak_service_kib","highest_pair","thermal_status","min_available_kib")},
                sample_ranges_pss_threads_fd=resources["external_ranges"],runtime=build["diagnostic_runtime"],
                close=resources["stages"]["closed"],main_closed=resources["stages"]["main_closed"],
                unavailable=["per-process CPU time","ui_apply","physical display","individual model Run time"],
                **window)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("trial",type=Path)
    print(json.dumps(load(p.parse_args().trial),indent=2))
