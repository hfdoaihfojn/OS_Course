"""Offline review for supp-known-34 only. The collector does not import this module."""
import json

from export_private_scores import validate_capture
from field_ledger import PIN, digest, need, packed
from heldout_protocol import load_protocol
from heldout_supplement_admission import SCORE_KEYS, admit


def review(raw, *, expected_sha, closed, plan, mapping, truth, witness, synthetic=False):
    need(digest(raw) == expected_sha and plan["slot"] == "supp-known-34", "raw SHA or approval scope")
    data = json.loads(raw)
    validate_capture(data, allow_synthetic=synthetic)
    limit = load_protocol(PIN)[1]["observation"]["window_ms"]
    rows = data["rows"]
    need(len(rows) >= 2 and data["stop_reason"] == "WINDOW_COMPLETE", "automatic stop required")
    last = rows[-1]
    need(rows[-2]["time_ms"] <= limit < last["time_ms"] <= data["capture_end_ms"],
         "one trailing event after the observation window required")
    need(last["outcome"] == "CANCELLED_AT_STOP" and last["candidates"] == 0 and
         last["target"] == last["template_version"] == -1 and last["config_version"] == "unconfigured" and
         all(last[k] is None for k in SCORE_KEYS), "not an empty stop event")
    need(last["frame_id"] > rows[-2]["frame_id"] and last["epoch"] >= rows[-2]["epoch"], "stop order")
    # Preserve the entire byte stream. The in-window view has a separate digest and no synthetic cutoff frame.
    view = packed(dict(data, rows=rows[:-1]))
    admit(view, expected_sha=digest(view), closed=closed, plan=plan, mapping=mapping,
          truth=truth, witness=witness, synthetic=synthetic)
    audit = dict(source_sha256=expected_sha, view_sha256=digest(view), source_rows=len(rows),
                 window_rows=len(rows)-1, stop_row=len(rows), stop_event_ms=last["time_ms"],
                 capture_end_ms=data["capture_end_ms"], window_ms=limit)
    return view, audit
