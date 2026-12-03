"""Audit one recorded K=1 synthetic or empty-scene instrumentation run, offline."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from audit_device import audit


def need(ok, message):
    if not ok:
        raise ValueError(message)


def summarize(folder):
    lines=(folder/"events.txt").read_text(encoding="utf-8",errors="replace").splitlines()
    synthetic=folder/"camera-synthetic-events.json"
    proxies={}
    if synthetic.exists():
        rows=json.loads(synthetic.read_bytes())
        expected=json.loads((folder/"camera-synthetic-local.json").read_bytes())
        compared=[r for r in rows if r["state"]=="CAMERA_RESULT"]
        need(len(compared)==1 and json.loads(compared[0]["summary"])==expected,"local/remote output mismatch")
        need(expected.get("status")=="THREE_MODELS_RAN" and len(expected)==12,"11 tensors required")
    else:
        rows=[]
        for line in lines:
            m=re.search(r"FaceOSCameraIPC\s*:\s*\{(state=.*)\}$",line)
            if m:
                row=dict(item.split("=",1) for item in m[1].split(", "))
                for key,value in row.items():
                    if re.fullmatch(r"-?\d+",value): row[key]=int(value)
                rows.append(row)
        sessions={r["session"] for r in rows if r["state"]=="REGISTER_SENT"}
        need(len(sessions)==1,"ambiguous camera run")
        session=sessions.pop()
        rows=[r for r in rows if r["session"]==session]
        for line in lines:
            m=re.search(r"proxy session=(\S+) frame=(\d+) outcome=(\w+) close=(\w+)",line)
            if m and m[1]==session:
                fid=int(m[2])
                need(fid not in proxies and m[4]=="ok","invalid proxy close")
                proxies[fid]=m[3]
        need(proxies and set(proxies)==set(range(1,max(proxies)+1)),"missing camera frame close")
        need(any(r["state"]=="CAMERA_RESULT" and r["summary"]=="NO_FACE" for r in rows),"no remote empty-scene result")
    ledger=audit(rows,1)
    ledger.pop("scope")
    offer={r["request"]:r for r in rows if r["state"]=="CAMERA_OFFER"}
    need(len(offer)==sum(r["state"]=="QUEUED" for r in rows),"unbound queue entry")
    need(len({r["frame"] for r in offer.values()})==len(offer),"duplicate camera frame")
    if proxies:
        need({r["frame"] for r in offer.values()}=={f for f,o in proxies.items() if o=="OFFERED"},"offer/proxy mismatch")
    for row in rows:
        if row["state"]=="CAMERA_RESULT":
            meta=offer[row["request"]]
            need(all(meta[k]==row[k] for k in ["camera_session","epoch","frame","sensor_ns"]),"stale or mismatched metadata")
    workers={r["remote_tid"] for r in rows if r["state"]=="REMOTE_RUN_START"}
    need(len(workers)==1,"multiple model workers")
    return dict(ledger=ledger,workers=list(workers),offered=len(offer),proxy_count=len(proxies),
                proxy_outcomes=dict(Counter(proxies.values())),dropped=sum(r["state"]=="DROPPED_QUEUED" for r in rows),
                scope="single short run",synthetic=synthetic.exists())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(json.dumps(summarize(parser.parse_args().folder),indent=2))
