"""Owner-first execution journal; ownership of historical objects stays in the original archives."""
import json
from collections import Counter
from field_ledger import ABSENT, PIN, classify, digest, history, need, packed, unique_id
from heldout_protocol import LABELS, load_protocol


REVIEWED_HEAD = "0ea28b8909e71902e3a1f6514265325c92dece5ed78548422f5513a15c621ba3"
SLOT17_EXPORT_HEAD = "e1a6fbdc6102779e98e6c75c5d0d036ed563e83068cac624124afb15663a2146"
POST25_HEAD = "1f3af95f2eb33e10b2183e9b1836172a8f126f1bd511157546eaaf426a500747"
POST25_OBSERVATION = "66b57e53907b4fad3e11e97348f6c9889f314fcffc97a3a8fb2f952fcd4ccc11"
NOTE_SHA = "e4c8c69d2563a2021769f798c59e8c6154f13293cca308f53d07f19cf8d98204"


def verified_review(root):
    rows, _ = history(root)
    need(len(rows) >= 10 and digest((root/"journal/0010.json").read_bytes()) == REVIEWED_HEAD,
         "reviewed receipt prefix mismatch")
    note=root/"deviations"/("operator-miskey-"+REVIEWED_HEAD[:16]+".json")
    need(digest(note.read_bytes()) == NOTE_SHA, "operator clarification mismatch")
    arm, end, export, closed = rows[6:10]
    need([r["event"] for r in (arm,end,export,closed)] == ["armed","observed_end","export","closed"]
         and arm["data"]["plan"]["slot"] == "test-known-12" and end["data"]["report"] == "start_unknown"
         and not end["data"]["witness"].strip() and arm["data"]["before"] == export["data"]["after"]
         and closed["data"] == dict(slot="test-known-12",status="start_unknown"), "review scope mismatch")


def audit_segment(root, order, parents, baseline, old_ids, inventory=None):
    verified_review(root)
    protocol, cfg, excluded = load_protocol(PIN)
    slots = [s for block in order["session_slots"] for s in block]
    rows, head = history(root)
    planned = Counter(s["group"] for s in slots)
    counts = {g:Counter(planned=n) for g,n in planned.items()}
    owners, sessions, used = {}, {}, set(old_ids)
    active = started = field_ended = None
    quarantine_keys = set()
    quarantine_ids = set()
    prior = baseline.copy()
    cursor = 0
    session_check = None
    for row in rows:
        kind, d = row["event"], row["data"]
        if kind == "quarantine_post25":
            need(row["previous"] == POST25_HEAD and cursor == 15 and active is None and
                 d == {"observation_sha256":POST25_OBSERVATION,"assigned_slot":None}, "post-25 approval scope")
            matches = [p for p in (root/"deviations").glob("post25-inventory-*.json")
                       if digest(p.read_bytes()) == POST25_OBSERVATION]
            need(len(matches) == 1,"post-25 observation")
            note = json.loads(matches[0].read_bytes())
            need(note["ledger_head"] == POST25_HEAD and not note["missing"] and not note["changed"]
                 and note["assigned_slot"] is None and not set(note["added"]).intersection(prior),"post-25 difference")
            after = dict(prior, **note["added"])
            fid = classify(prior, after, "saved")
            folder = root/"deviations"/"post25-unassigned"
            for key, sha in note["added"].items():
                area, name = key.split("/")
                need(name == fid and digest((folder/area/(fid+".json")).read_bytes()) == sha,"quarantine backup SHA")
            cap = json.loads((folder/"scores"/(fid+".json")).read_bytes())
            mapping = json.loads((folder/"maps"/(fid+".json")).read_bytes())
            session, attempt = cap["camera_session"], cap["attempt"]
            need(cap["file_id"] == fid and session == cap["session"] == mapping["camera_session"] and
                 len({session,attempt,fid}) == 3 and all(unique_id(x) for x in (session,attempt,fid)) and
                 not {fid,attempt}.intersection(used)
                 and not {fid,attempt}.intersection(owners) and session not in used - set(owners), "quarantine identifiers")
            quarantine_ids.update((session,attempt,fid))
            used.update(quarantine_ids)
            quarantine_keys.update(note["added"])
            prior = after
        elif kind == "session_ended_after_slot17":
            expected = [s["slot"] for s in slots[7:10]]
            need(cursor == 7 and active is None and row["seq"] == 23 and
                 rows[21]["previous"] == SLOT17_EXPORT_HEAD and rows[21]["event"] == "closed" and
                 rows[21]["data"]["slot"] == "test-known-17" and rows[21]["data"]["status"] == "recorded" and
                 expected == ["test-known-18","test-known-19","test-known-20"] and
                 d == dict(unexecuted=expected,reason="operator_exited_camera",session=session_check),
                 "incorrect slot-17 interruption")
            cursor = 10
            session_check = None
        elif kind == "session_interrupted":
            expected = [s["slot"] for s in slots[2:5]]
            need(row["previous"] == REVIEWED_HEAD and cursor == 2 and active is None and
                 expected == ["test-known-13","test-known-14","test-known-15"] and
                 d == dict(unexecuted=expected,reason="camera_session_changed",session=session_check),
                 "invalid interrupted session")
            cursor = 5
            session_check = None
        elif kind == "session":
            need(active is None and cursor < len(slots) and d["session"] == slots[cursor]["session_plan"], "session order")
            need(d["before"] == prior and d["checks"]["binding"] == cfg["binding"] and
                 d["checks"]["consent"] is True and d["checks"]["photo_c_distinct"] is (True if slots[cursor]["group"] == "screen" else None) and
                 d["checks"]["policy_asset_absent"] is True, "session preflight")
            need(d["parents"] == parents and d["checks"]["extension_sha256"] == parents["field_extension"], "wrong parents")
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
                need(field_ended is None and d["report"] in ABSENT | {"saved"} and (bool(d["witness"].strip()) or row["seq"] == 8), "missing witness")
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
        need(local==set(prior)-set(baseline)-quarantine_keys,"orphan backup files")
    for g in counts:
        count = counts[g]
        count["unexecuted"] = planned[g] - sum(count[s] for s in ("recorded", *ABSENT)) - int(active is not None and active["group"]==g)
    return dict(cursor=cursor, active=active, counts=counts, inventory=prior, head=head, quarantine_ids=quarantine_ids)
