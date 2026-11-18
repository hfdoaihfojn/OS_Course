"""Seal a completed or explicitly paused acquisition before any score replay."""
import argparse
import json
from collections import Counter
from pathlib import Path

from field_collect import PRIVATE, checks, inventory
from field_ledger import PIN, audit, digest, history, need, now, packed, write_once
from heldout_protocol import ROOT, load_protocol

EVIDENCE=ROOT/"docs/evidence/m4/independent-field-20261118"


def coverage(rows, duration, rules):
    """Metadata-only projection of the frozen identity_sequence time/window checks."""
    times=[r["time_ms"] for r in rows]
    window, gap=rules["window_ms"],rules["max_gap_ms"]
    if any(type(t) is not int or t<0 or t>window for t in times):
        return "invalid_time_or_over_window"
    keys=[(r["epoch"],r["frame_id"]) for r in rows]
    if len(set(keys))!=len(keys) or any(a>=b for a,b in zip(times,times[1:])):
        return "invalid_time_or_duplicate"
    if type(duration) is not int or duration<0 or (times and duration<times[-1]):
        return "invalid_capture_end"
    full=(duration>=window and bool(times) and times[0]<=gap and window-times[-1]<=gap
          and all(b-a<=gap for a,b in zip(times,times[1:])))
    return "complete" if full else "truncated"


def summarize():
    cfg=load_protocol(PIN)[1]
    bindings=checks()
    state=audit(PRIVATE,inventory())
    records,head=history(PRIVATE)
    private_heads={digest((PRIVATE/"journal"/f"{r['seq']:04d}.json").read_bytes()):r for r in records}
    seals=sorted((EVIDENCE/"session-seals").glob("*.json"))
    slots=load_protocol(PIN)[0]["slots"]
    closed=[r for r in records if r["event"]=="closed"]
    last_by_session={slots[i]["session_plan"]:r for i,r in enumerate(closed) if (i+1)%5==0}
    need({p.stem for p in seals}==set(last_by_session),"session seal coverage")
    for p in seals:
        seal=json.loads(p.read_bytes())
        need(seal["protocol"]==PIN and seal["extension"]==bindings["extension_sha256"] and
             private_heads.get(seal["head"])==last_by_session[p.stem] and
             seal["slots_closed"]==slots.index(next(s for s in slots if s["slot"]==last_by_session[p.stem]["data"]["slot"]))+1,"session checkpoint")
    coverage_counts={g:Counter() for g in state["counts"]}
    deviations=Counter()
    lock=json.loads((ROOT/"docs/models/model-lock.json").read_bytes())
    models={m["id"]:m for m in lock["models"]}
    expected={"m3/spec.json":"scrfd_500m_kps","m4/edgeface_xxs.json":"edgeface_xxs","m4/minifas_v2.json":"minifas_v2"}
    for i,event in enumerate(closed):
        row=event["data"]
        if row["status"]!="recorded":
            continue
        fid=row["file_id"]
        cap=json.loads((PRIVATE/"scores"/(fid+".json")).read_bytes())
        mapping=json.loads((PRIVATE/"maps"/(fid+".json")).read_bytes())
        need(set(cap["assets"])==set(expected),"capture models")
        for name,mid in expected.items():
            spec=cap["assets"][name]
            need(spec["id"]==mid and spec["weight_sha256"]==models[mid]["sha256"] and
                 spec["onnx_sha256"]==models[mid]["converted_onnx_sha256"],"capture model lock")
        need(all(digest(v.encode())==cfg["binding"]["template_id_sha256"] for v in mapping["candidates"].values()),"anonymous template mismatch")
        need(all(r["candidates"]<=1 and r["template_version"] in (-1,8) and r["config_version"]=="unconfigured" for r in cap["rows"]),"template or policy mismatch")
        if any(r["template_version"]==-1 for r in cap["rows"]):
            deviations["presentation_with_unavailable_row_template_version"]+=1
        outcome=coverage(cap["rows"],cap["capture_end_ms"],cfg["observation"])
        coverage_counts[slots[i]["group"]][outcome]+=1
    return dict(protocol=PIN,extension=bindings["extension_sha256"],journal_head=head,utc=now(),
                slots_closed=state["cursor"],session_seals=len(seals),counts=state["counts"],
                file_pairs=len(state["inventory"])//2,time_coverage=coverage_counts,metadata_flags=deviations,
                no_decision="pending independent evaluation",evaluation_run=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seal",action="store_true")
    args=parser.parse_args()
    result=summarize()
    if args.seal:
        write_once(EVIDENCE/("field-summary-"+result["journal_head"][:16]+".json"),packed(result))
    print(json.dumps(result,indent=2))
