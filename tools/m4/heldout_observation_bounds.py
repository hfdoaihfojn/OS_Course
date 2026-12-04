"""Build local time bounds from SHA-bound recordings (no model or threshold search)."""
import json
from pathlib import Path
from field_ledger import history, digest, need, packed
import heldout_eligibility as gate

def generate():
    manifest, view = gate.qualify()
    archived = (gate.EVIDENCE / "eligibility.json").read_bytes()
    need(packed(manifest) == archived, "qualification changed")
    locations = {}
    for root in (gate.owner.PRIVATE, gate.owner.SEG, gate.supplement.SEG, gate.unknown.SEG, gate.screen.SEG):
        for receipt in history(root)[0]:
            r = receipt["data"]
            if receipt["event"] == "closed" and "file_id" in r:
                locations[r["slot"]] = root/"scores"/(r["file_id"]+".json")
    bounds = {}
    for row in manifest["primary"]+manifest["supplement"]:
        if row["analysis"] != "fixed_replay_candidate" and row["slot"] != "test-known-17":
            continue
        raw = locations[row["slot"]].read_bytes()
        need(digest(raw)==row["sha256"]["scores"], "source binding")
        if "boundary" in row:
            need(digest(view)==row["boundary"]["view_sha256"], "analysis view")
            raw=view
        cap=json.loads(raw)
        times=[f["time_ms"] for f in cap["rows"]]
        need(len(times)==row["row_count"] and bool(times), "expected observed rows")
        bounds[row["slot"]]=dict(first_ms=times[0],last_ms=times[-1],capture_end_ms=cap["capture_end_ms"],
                                 largest_gap_ms=max((b-a for a,b in zip(times,times[1:])),default=0),
                                 input_sha256=digest(raw))
    return bounds

if __name__=="__main__":
    import sys
    with Path(sys.argv[1]).open("x",encoding="utf-8",newline="\n") as out:
        json.dump(generate(),out,indent=2,sort_keys=True)
        out.write("\n")
