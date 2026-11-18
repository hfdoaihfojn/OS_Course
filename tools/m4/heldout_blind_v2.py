"""Field metadata audit. No calls to scoring, PAD replay, ranking or accuracy metrics."""
import json
from collections import Counter
from pathlib import Path

from field_collect import PRIVATE, verify_extension
from field_ledger import PIN, audit, digest, history, now, write_once, packed, need
from heldout_admission_v2 import VERSION, admit
from heldout_protocol import ROOT, load_protocol

FIRST_HEAD = "4729eaf57c5c47dcbf009f5c0dcbd812b2701de51faaf9cdb35076e04822dff0"
EXPECTED = {"CANCELLED_AT_STOP":5,"CANCELLED_STALE_RESULT":2,"NO_FACE":2,"NO_RESULT":13}
EV = ROOT/"docs/evidence/m4/heldout-admission-v2"
FIRST_SEAL = ROOT/"docs/evidence/m4/independent-field-20261118/session-seals/test-known-session-01.json"


def inspect_file(closed, plan, inventory):
    fid = closed["file_id"]
    parts = {area:(PRIVATE/area/(fid+".json")).read_bytes() for area in ("scores","maps","truth")}
    pins = {area:digest(raw) for area,raw in parts.items()}
    need(pins["maps"]==inventory["maps/"+fid] and pins["truth"]==closed["truth_sha256"],"sidecar SHA")
    raw,counts=admit(parts["scores"],expected_sha=inventory["scores/"+fid],closed=closed,plan=plan,
                     mapping=json.loads(parts["maps"]),truth=json.loads(parts["truth"]))
    rows=json.loads(raw)["rows"]
    return dict(slot=plan["slot"],sha256=pins,rows=len(rows),model_v8=counts["MODEL_RESULT"],
                sentinel=dict(Counter(r["outcome"] for r in rows if r["template_version"]==-1)),
                passed=len(rows),failed=0)


def first_group():
    verify_extension()
    state=audit(PRIVATE)
    receipts,_=history(PRIVATE)
    seal=json.loads(FIRST_SEAL.read_bytes())
    need(seal["head"]==FIRST_HEAD==digest((PRIVATE/"journal/0026.json").read_bytes()) and
         seal["protocol"]==PIN and seal["extension"]==verify_extension() and seal["slots_closed"]==5 and
         receipts[25]["data"]["slot"]=="test-known-05" and receipts[25]["event"]=="closed","first group checkpoint")
    entries=[r["data"] for r in receipts[:26] if r["event"]=="closed"]
    slots=load_protocol(PIN)[0]["slots"]
    need(len(entries)==5 and all(e["status"]=="recorded" for e in entries),"first group size")
    files=[]
    for entry,plan in zip(entries,slots):
        try:
            files.append(inspect_file(entry,plan,state["inventory"]))
        except (ValueError,KeyError,TypeError) as err:
            files.append(dict(slot=plan["slot"],conflict_type=type(err).__name__,row=getattr(err,"index",None),
                              error=str(err) if isinstance(err,ValueError) else "invalid field"))
    total=Counter()
    for f in files: total.update(f.get("sentinel",{}))
    return dict(version=VERSION,protocol_sha256=PIN,checker_sha256={
        p:digest((ROOT/"tools/m4"/p).read_bytes().replace(b"\r\n",b"\n"))
        for p in ("heldout_admission_v2.py","heldout_blind_v2.py")},
        utc=now(),first_session_head=FIRST_HEAD,files=files,sentinel_counts=dict(total),
        passed=total==EXPECTED and all("error" not in f for f in files),effect_evaluation=False)


if __name__=="__main__":
    report=first_group()
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report["passed"] else 1)
