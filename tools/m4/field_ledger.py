"""Blinded held-out field journal v1. The parent protocol and replay remain immutable."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from heldout_protocol import LABELS, load_protocol, need

PIN = "ea7cfe4fac043b776a5dc03a65315867d9941f04560e2351e911ada9349158a7"
SCHEMA = "m4-field-ledger-v1"
ABSENT = {"failed", "cancelled", "start_unknown"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def write_once(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as dest:
        dest.write(raw)
        dest.flush()
        import os
        os.fsync(dest.fileno())


def receipt(root, kind, **data):
    """Exclusive sequence numbers also prevent two operators racing the same slot."""
    events, last = history(root)
    body = dict(seq=len(events)+1, previous=last, schema=SCHEMA, utc=now(), event=kind, data=data)
    raw = packed(body)
    name = f"{body['seq']:04d}.json"
    write_once(root/"journal"/name, raw)
    write_once(root/"seals"/name, packed({"sha256": digest(raw), "previous": last}))
    return body


def history(root):
    items = []
    previous = PIN
    paths = sorted((root/"journal").glob("*.json"))
    need([p.name for p in paths] == sorted(p.name for p in (root/"seals").glob("*.json")), "receipt/seal gap")
    for i, path in enumerate(paths, 1):
        raw = path.read_bytes()
        row = json.loads(raw)
        seal = json.loads((root/"seals"/path.name).read_bytes())
        need(row["schema"] == SCHEMA and row["seq"] == i and path.name == f"{i:04d}.json"
             and row["previous"] == previous and seal == {"previous":previous, "sha256":digest(raw)}, "receipt integrity")
        stamp = datetime.fromisoformat(row["utc"])
        need(stamp.tzinfo is not None and (not items or stamp >= datetime.fromisoformat(items[-1]["utc"])), "clock order")
        items.append(row)
        previous = digest(raw)
    return items, previous


def unique_id(value):
    return str(UUID(value)) == value


def classify(before, after, reported):
    need(all(after.get(k) == v for k, v in before.items()), "removed or changed prior file")
    added = set(after) - set(before)
    if not added:
        need(reported in ABSENT, "reported save has no file")
        return None
    need(reported == "saved", "existing file conflicts with field outcome")
    ids = {k.split("/")[1] for k in added}
    need(len(ids) == 1, "multiple files for one attempt")
    fid = ids.pop()
    need(unique_id(fid) and added == {"scores/"+fid, "maps/"+fid}, "unpaired file")
    return fid


def audit(root, inventory=None):
    protocol, cfg, excluded = load_protocol(PIN)
    slots = protocol["slots"]
    rows, head = history(root)
    counts = {g:Counter(planned=30) for g in LABELS}
    owners, sessions, used = {}, {}, set()
    active = started = field_ended = None
    prior = {}
    cursor = 0
    session_check = None
    for row in rows:
        kind, d = row["event"], row["data"]
        if kind == "session":
            need(active is None and cursor < len(slots) and d["session"] == slots[cursor]["session_plan"], "session order")
            need(d["before"] == prior and d["checks"]["binding"] == cfg["binding"] and
                 d["checks"]["consent"] is True and d["checks"]["photo_c_distinct"] is True and
                 d["checks"]["policy_asset_absent"] is True, "session preflight")
            session_check = d["session"]
        elif kind == "armed":
            need(active is None and cursor < len(slots) and d["plan"] == slots[cursor]
                 and d["plan"]["session_plan"] == session_check and d["before"] == prior, "slot registration")
            active = d["plan"]
            started = field_ended = None
        elif kind in ("started","observed_end","export","closed"):
            need(active is not None and d["slot"] == active["slot"], "wrong active slot")
            if kind == "started":
                need(started is None and field_ended is None, "duplicate start")
                started = row["utc"]
            elif kind == "observed_end":
                need(field_ended is None and d["report"] in ABSENT | {"saved"} and bool(d["witness"].strip()), "missing witness")
                need(started is not None or d["report"] == "start_unknown", "unwitnessed start")
                field_ended = d
            elif kind == "export":
                need(field_ended is not None and "after" not in field_ended, "unexpected export")
                for k, value in d["after"].items():
                    area, fid = k.split("/")
                    need(area in ("scores","maps") and unique_id(fid), "file path")
                    if prior.get(k) != value:
                        need(digest((root/area/(fid+".json")).read_bytes()) == value, "backup SHA")
                field_ended = dict(field_ended, after=d["after"])
            else:
                need(field_ended is not None and "after" in field_ended, "missing frozen export")
                after, report = field_ended["after"], field_ended["report"]
                fid = classify(prior, after, report)
                count = counts[active["group"]]
                if started:
                    count["started"] += 1
                if fid is None:
                    need(d["status"] == report and d.get("file_id") is None, "failure conflict")
                    count[report] += 1
                else:
                    cap = json.loads((root/"scores"/(fid+".json")).read_bytes())
                    mapping = json.loads((root/"maps"/(fid+".json")).read_bytes())
                    sess, att = cap["camera_session"], cap["attempt"]
                    need(d["status"] == "recorded" and (d["file_id"],d["attempt"],d["camera_session"]) == (fid,att,sess)
                         and fid == cap["file_id"] and sess == cap["session"] == mapping["camera_session"], "runtime identity")
                    need(cap["label"] == LABELS[active["group"]] and cap["alignment"] == cfg["binding"]["alignment"]
                         and cap["device"] == cfg["binding"]["device"] and cap["synthetic_only"] is False, "capture binding")
                    need(all(unique_id(x) and digest(x.encode()) not in excluded for x in (sess,att,fid))
                         and len({att,fid,sess}) == 3 and not used.intersection((att,fid,sess))
                         and att not in owners and fid not in owners, "reused identity")
                    used.update((att,fid))
                    plan = active["session_plan"]
                    need(owners.setdefault(sess,plan) == plan and sessions.setdefault(plan,sess) == sess, "camera session reused or switched")
                    need(d["stop_reason"] == cap["stop_reason"] and d["duration_ms"] == cap["capture_end_ms"], "end metadata")
                    truth = packed(dict(slot=active,attempt=att,camera_session=sess,file_id=fid,
                                        identity_label="unknown" if active["group"]=="unknown" else "known",
                                        presentation="screen-photo-C" if active["group"]=="screen" else "live",
                                        template_id_sha256=None if active["group"]=="unknown" else cfg["binding"]["template_id_sha256"],
                                        template_version=cfg["binding"]["template_version"],protocol=PIN))
                    need((root/"truth"/(fid+".json")).read_bytes()==truth and digest(truth)==d["truth_sha256"],"truth binding")
                    count["recorded"] += 1
                    if cap["stop_reason"] in ("USER_STOP","PAGE_STOP","DELETE"):
                        count["saved_with_stop_or_cancel"] += 1
                    if cap["stop_reason"] != "WINDOW_COMPLETE":
                        count["early_or_other_stop"] += 1
                prior = after
                active = None
                cursor += 1
        else:
            raise ValueError("unknown event")
    if inventory is not None:
        need(active is None and prior == inventory, "unresolved or orphan device files")
        local = {area+"/"+p.stem for area in ("scores","maps") for p in (root/area).glob("*.json")}
        need(local==set(prior),"orphan backup files")
    for g in LABELS:
        count = counts[g]
        count["unexecuted"] = 30 - sum(count[s] for s in ("recorded", *ABSENT)) - int(active is not None and active["group"]==g)
    return dict(cursor=cursor, active=active, counts=counts, inventory=prior, head=head)
