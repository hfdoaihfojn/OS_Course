"""Recompute this stopped batch from its frozen configuration and sealed journals."""
from pathlib import Path
import hashlib
import json
from audit_wall_preflight import audit, need

def verify(root):
    def read(path):
        return json.loads(path.read_bytes())
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    freeze=root/"freeze.json"
    cfg=read(freeze)
    need(cfg["rotation"]==0 and cfg["protocol"]==sha(root/"protocol.md"),"frozen rules")
    pre=[audit(p) for p in sorted((root/"preflight").glob("preflight-*"))]
    need(len(pre)==2 and pre[0]["session"]!=pre[1]["session"] and all(p["config"][:7]==[640,480,0,0,0,640,480] for p in pre),"preflight")
    d=root/"run-01"
    condition=read(d/"condition.json")
    need(condition==dict(source="wall",mode="regular",rotation=0,freeze=sha(freeze)),"batch binding")
    need(sorted(root.glob("run-??"))==[d],"unexpected additional runs")
    seal=read(d/"seal.json")
    rows=[]
    for file in ("events.jsonl","samples.jsonl"):
        need(sha(d/file)==seal["sha256"][file],"journal SHA")
        rows.extend(map(json.loads,(d/file).read_bytes().splitlines()))
    need(sorted(r["record_seq"] for r in rows)==list(range(1,seal["records"]+1)),"sequence")
    proxy,=[r for r in rows if r["kind"]=="proxy"]
    need((proxy["raw_w"],proxy["raw_h"],proxy["rotation"],proxy["outcome"],proxy["close"])==(640,480,270,"ROTATION_MISMATCH","ok"),"stopped frame")
    states=[r["state"] for r in rows if r["kind"]=="ledger"]
    need(states==["REMOTE_READY","REGISTER_SENT","REMOTE_REGISTERED","CLOSING","REMOTE_CLOSED","LOCAL_CLOSED","UNBOUND"],"stop/close")
    return dict(preflight_frames=[p["proxies"] for p in pre],expected_rotation=0,observed_rotation=270,formal_frames=1,formal_window_samples=0,model_dispatches=0,not_run=5,trace_collected=False)

if __name__=="__main__":
    import sys
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
