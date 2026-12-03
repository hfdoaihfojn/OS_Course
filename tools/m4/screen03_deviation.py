"""Blinded, byte-preserving input contract for the frozen independent test."""
import json
from collections import Counter

from export_private_scores import validate_capture
from field_ledger import PIN, digest, need
from heldout_protocol import LABELS, ROOT, load_protocol

REVIEWED_SHA = "36dc1e1138a660e9801dff351c7d84d3acb83c5b3482fe2d9d214e12d734e820"
DEVIATION = "operator_reported_self_in_frame_with_photo_C"
REVIEWED = {
    REVIEWED_SHA: ("test-screen-03", DEVIATION, False),
    "b717074a6f9bf3a5f506ea8f545c08201f38fa6887f8b2311e2b0bd081c390b0": ("test-screen-08", "operator_reports_possible_self_in_frame", None),
}
VERSION = "screen-reviewed-multiface-v2"
EMPTY_EVENTS = {"CANCELLED_AT_STOP", "CANCELLED_STALE_RESULT", "NO_FACE", "NO_RESULT"}
SCORE_KEYS = ("pad", "cosine", "gap", "top_candidate")
MODELS = {"m3/spec.json":"scrfd_500m_kps", "m4/edgeface_xxs.json":"edgeface_xxs",
          "m4/minifas_v2.json":"minifas_v2"}


class RowConflict(ValueError):
    def __init__(self, index, reason):
        self.index = index  # one-based position, never a score or private identifier
        super().__init__(reason)


def admit(raw, *, expected_sha, closed, plan, mapping, truth, witness, synthetic=False):
    """Call only with receipts verified against the field chain (or a synthetic fixture)."""
    spec = REVIEWED.get(expected_sha)
    need(spec is not None and plan["slot"] == spec[0] and
         closed.get("presentation_deviation") == spec[1] and "pure_screen" in closed and
         closed["pure_screen"] is spec[2], "review scope or operator disposition")
    if spec[2] is None:
        need(closed.get("actual_presentation") == "unconfirmed" and
             closed.get("confirmed_pure_screen_eligible") is False, "unknown presentation required")
    protocol, cfg, excluded = load_protocol(PIN)
    bind = cfg["binding"]
    need(digest(raw) == expected_sha, "capture SHA")
    cap = json.loads(raw)
    session, attempt, fid = (closed[k] for k in ("camera_session", "attempt", "file_id"))
    need(plan in protocol["slots"] and truth["slot"] == plan and closed["slot"] == plan["slot"]
         and closed["status"] == "recorded" and truth["protocol"] == PIN, "slot binding")
    need(session == cap["session"] == cap["camera_session"] == mapping["camera_session"] == truth["camera_session"]
         and attempt == cap["attempt"] == truth["attempt"] and fid == cap["file_id"] == truth["file_id"]
         and len({session,attempt,fid}) == 3
         and all(digest(v.encode()) not in excluded for v in (session,attempt,fid)), "runtime binding")
    need(cap["synthetic_only"] is synthetic and cap["contract_revision"] == 2 and
         cap["label"] == LABELS[plan["group"]] and cap["device"] == bind["device"]
         and cap["alignment"] == bind["alignment"] and truth["template_version"] == bind["template_version"] == 8,
         "source binding")
    template_pin = digest(b"synthetic-enrolled") if synthetic else bind["template_id_sha256"]
    expected_template = None if plan["group"] == "unknown" else template_pin
    need(truth["template_id_sha256"] == expected_template and mapping["schema"] == "m4-candidate-map-v1",
         "template origin")
    aliases = mapping["candidates"]
    need(all(digest(v.encode()) == template_pin for v in aliases.values()), "mapped template origin")
    lock = (ROOT/"docs/models/model-lock.json").read_bytes()
    need(digest(lock) == bind["model_lock_sha256"], "model lock")
    by_id = {m["id"]:m for m in json.loads(lock)["models"]}
    need(set(cap["assets"]) == set(MODELS), "model set")
    for key, mid in MODELS.items():
        spec, model = cap["assets"][key], by_id[mid]
        need(spec["id"] == mid and spec["weight_sha256"] == model["sha256"] and
             spec["onnx_sha256"] == model["converted_onnx_sha256"], "model source")
    need(witness["camera_session"] == session and witness["plan"] == plan
         and type(witness["frame"]) is int and witness["frame"] >= 0
         and type(witness["epoch"]) is int and witness["epoch"] >= 0, "camera witness")
    prev_frame, prev_time = witness["frame"], -1
    prev_epoch, last_target = witness["epoch"], 0
    counts = Counter()
    for i, row in enumerate(cap["rows"], 1):
        def check(condition, why):
            if not condition:
                raise RowConflict(i, why)
        frame, when, epoch, target, version, n = (row[k] for k in
            ("frame_id","time_ms","epoch","target","template_version","candidates"))
        check(all(type(v) is int for v in (frame,when,epoch,target,version,n)), "row integer")
        check(frame > prev_frame and prev_time < when <= cfg["observation"]["window_ms"]
              and 0 <= epoch and epoch >= prev_epoch and row["config_version"] == "unconfigured", "frame/time/epoch/config")
        prev_frame, prev_time, prev_epoch = frame, when, epoch
        kind = row["outcome"]
        if kind == "MODEL_RESULT":
            check(version == 8 and target > 0 and n in (0,1) and row["pad"] is not None, "model version/target/evidence")
            check(row["gap"] is None and ((n == 0 and row["cosine"] is None and row["top_candidate"] is None)
                  or (n == 1 and row["cosine"] is not None and row["top_candidate"] in aliases)), "candidate binding")
        else:
            check(n == 0 and all(row[k] is None for k in SCORE_KEYS), "non-result carries evidence")
            if version == -1:
                check((kind in EMPTY_EVENTS or kind in ("CANCELLED_BEFORE_RUN", "MULTIPLE_FACES")) and target == -1, "unapproved sentinel event/target")
            else:
                # A stale model result retains the model's original target and version after its scores are cleared.
                check(version == 8 and kind == "CANCELLED_STALE_RESULT" and target > 0, "non-result version/target")
        if target > 0:
            check(target >= last_target, "target rollback")
            last_target = target
        counts[kind] += 1
    validate_capture(cap, allow_synthetic=synthetic)
    return raw, counts
