"""Reconstruct the stopped wall trial without admitting it to a performance window."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from audit_request import stages
from audit_trial_journal import rows
from audit_device import audit
from audit_combined import require

def inspect(folder):
    seal=json.loads((folder/"seal.json").read_bytes())
    for name in ("events.jsonl","samples.jsonl"):
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest()==seal["sha256"][name],"sealed "+name)
    events=rows(folder/"events.jsonl")
    samples=rows(folder/"samples.jsonl")
    require(sorted(r["record_seq"] for r in events+samples)==list(range(1,seal["records"]+1)),"sequence")
    require(len(set(r["session"] for r in events+samples))==1,"session")
    ledger=[r for r in events if r["kind"]=="ledger"]
    permits=audit(ledger,1)
    proxy=[r for r in events if r["kind"]=="proxy"]
    require(sorted(r["frame"] for r in proxy)==list(range(1,len(proxy)+1)),"frames")
    require(all(r["close"]=="ok" and r["callback_ns"]<=r["close_ns"]<=r["ns"] for r in proxy),"close")
    indexed={r["frame"]:r for r in proxy}
    counters=Counter(r["state"] for r in ledger)
    outcomes=[]
    for ui in (r for r in ledger if r["state"]=="UI_APPLIED"):
        rid=ui["request"]
        phases={r["state"]:r for r in ledger if r.get("request")==rid}
        offer=phases["CAMERA_OFFER"]
        res=phases["CAMERA_RESULT"]
        frame=indexed[offer["frame"]]
        require(all(ui[k]==res[k]==offer[k] for k in ("frame","camera_session","epoch")),"frame join")
        require(ui["generation"]==res["generation"]==phases["DISPATCH"]["generation"],"generation")
        times=[frame["callback_ns"],offer["convert_start"],offer["convert_end"],frame["close_ns"],phases["QUEUED"]["ns"],phases["DISPATCH"]["ns"],phases["SENT"]["sent_ns"],phases["REMOTE_ACCEPTED"]["remote_ns"],phases["REMOTE_RUN_START"]["remote_ns"],phases["REMOTE_RESULT"]["remote_ns"],res["ns"],ui["ns"]]
        require(times==sorted(times),"request order")
        spans=stages(phases)
        outcomes.append(dict(request=rid,frame=ui["frame"],epoch=ui["epoch"],generation=ui["generation"],status=res["summary"],timestamps_ns=times,worker_tid=phases["REMOTE_RUN_START"]["remote_tid"],model_spans_ns=spans))
    first=next(r["ns"] for r in ledger if r["state"]=="UI_APPLIED")
    stop=next(r["ns"] for r in ledger if r["state"]=="CLOSING")
    require(stop<first+2_000_000_000,"expected stop before window")
    return dict(formal_window_reached=False,formal_n=0,formal_fps=None,formal_p95=None,ns_first_ui_to_closing=stop-first,
                session=ledger[0]["session"],states=counters,ownership=permits,proxy_count=len(proxy),samples=len(samples),
                camera_geometry=sorted({(r["raw_w"],r["raw_h"],r["rotation"]) for r in proxy}),applied=outcomes)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("trial",type=Path)
    print(json.dumps(inspect(p.parse_args().trial),indent=2))
