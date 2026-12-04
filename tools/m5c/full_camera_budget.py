"""Join historical camera events within each request. Report sampled and allocated units separately."""
import json
import re
import statistics
from audit_device import audit
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WALL = ROOT / "docs/evidence/m5c/camera-k1-20261203/device-wall-02"

def camera(rows, expected_summary="NO_FACE"):
    ledger_rows = []
    for line in rows:
        if "FaceOSCameraIPC: {" not in line:
            continue
        fields = dict(re.findall(r"(\w+)=([^,} ]+)", line.split("FaceOSCameraIPC: {",1)[1]))
        ledger_rows.append({k:int(v) if re.fullmatch(r"-?\d+",v) else v for k,v in fields.items()})
    return camera_rows(ledger_rows, expected_summary)

def camera_rows(ledger_rows, expected_summary=None):
    by_state = defaultdict(dict)
    for fields in ledger_rows:
        state = fields["state"]
        if state not in ("CAMERA_OFFER", "CAMERA_RESULT", "PHYSICAL_RELEASED"):
            continue
        key = fields["session"], fields["request"]
        if key in by_state[state]:
            raise ValueError("duplicate " + state)
        by_state[state][key] = fields
    audit(ledger_rows, 1)
    # Compare receipt times as well as remote proof times checked by the ledger.
    dispatched, proofs, releases = {}, {}, {}
    slot_closed, local_closed = {}, {}
    for row in ledger_rows:
        state, ns = row["state"], row["ns"]
        slot = (row.get("slot"), row.get("generation"))
        key = (row.get("request"), *slot)
        if state == "DISPATCH":
            if key in dispatched: raise ValueError("repeated dispatch")
            dispatched[key] = ns
        elif state == "REMOTE_RELEASED":
            proofs[key] = ns
        elif state == "REMOTE_CLOSED":
            if slot in slot_closed: raise ValueError("duplicate close proof")
            slot_closed[slot] = ns
        elif state == "PHYSICAL_RELEASED":
            proof = proofs.get(key, slot_closed.get(slot))
            if proof is None or not dispatched[key] <= proof <= ns:
                raise ValueError("physical release outside dispatch/proof interval")
            releases[key] = ns
        elif state == "LOCAL_CLOSED":
            if slot in local_closed or slot not in slot_closed or ns < slot_closed[slot]:
                raise ValueError("invalid local close")
            local_closed[slot] = ns
    if dispatched.keys() != releases.keys() or not dispatched:
        raise ValueError("incomplete physical releases")
    for (rid,slot,generation), ns in releases.items():
        if ns > local_closed.get((slot,generation), -1):
            raise ValueError("physical release after local close or missing close")
    times = []
    for key, result in by_state["CAMERA_RESULT"].items():
        offer = by_state["CAMERA_OFFER"][key]
        release = by_state["PHYSICAL_RELEASED"][key]
        if any(offer[k] != result[k] for k in ("frame","camera_session","epoch","sensor_ns","pid")):
            raise ValueError("camera frame binding")
        if not int(offer["ns"]) <= int(result["ns"]) <= int(release["ns"]):
            raise ValueError("result event order")
        if expected_summary is not None and result["summary"] != expected_summary:
            raise ValueError("different camera workload")
        times.append((int(result["ns"])-int(offer["ns"]))/1e6)
    return dict(offers=len(by_state["CAMERA_OFFER"]), results=len(times),
                releases=len(by_state["PHYSICAL_RELEASED"]), offer_to_result_ms={
                    "min":min(times),"median":statistics.median(times),"max":max(times)})

def main():
    result = camera((WALL/"events.txt").read_text().splitlines())
    audit = json.loads((WALL/"audit.json").read_bytes())
    if [result["offers"],result["releases"]] != [audit["proxy_count"],audit["ledger"]["remote_results"]]:
        raise ValueError("historical camera counts differ")
    print(json.dumps(dict(camera_wall=result, main_stages=[s for s in audit["samples"] if s["stage"].startswith("main")],
        capacity_bytes=dict(slot_k1=1280*720*3, slots_k2=2*1280*720*3,
          queue_q2=2*1280*720*3, yuv420_packed_720p=1280*720*3//2,
          scrfd_fp32=640*640*3*4, edge_fp32=112*112*3*4, pad_fp32=80*80*3*4,
          scrfd_outputs_fp32=(12800+3200+800)*(1+4+10)*4)),indent=2))

if __name__ == "__main__":
    main()
