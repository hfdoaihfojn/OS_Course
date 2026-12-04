"""Offline qualification only. Archived truth sidecars encode planned labels."""
import json

import heldout_owner_first as owner
import heldout_owner_resume_16 as owner_resume
import heldout_owner_supplement as supplement
import heldout_screen_primary as screen
import heldout_unknown_primary as unknown
from export_private_scores import validate_capture
from field_ledger import PIN, audit, digest, history, need, packed, write_once
from heldout_protocol import LABELS, ROOT, load_protocol
from supplement_stop_boundary import review

EVIDENCE = ROOT / "docs/evidence/m4/eligibility-20261204"
VIEW = owner.PRIVATE.parent / "independent-analysis-views" / "supp-known-34-window-v1.json"
UNREGISTERED = {"test-known-%02d" % n for n in (10, 13, 14, 15, 18, 19, 20)}
DEVIATIONS = {
    "test-screen-03": ("screen", "confirmed_self_and_photo", "mixed", "mixed_separate"),
    "test-screen-04": ("unknown", "wrong_option_scene_unconfirmed", "unconfirmed", "source_conflict"),
    "test-screen-08": ("screen", "possible_self_in_frame", "unconfirmed", "source_unconfirmed"),
}


def source_gate(plan, app_label, closed):
    slot, group = plan["slot"], plan["group"]
    need(slot == closed["slot"], "wrong slot")
    if slot in DEVIATIONS:
        app, observation, presentation, gate = DEVIATIONS[slot]
        need(group == "screen" and app_label == LABELS[app], "deviation scope")
        if slot == "test-screen-03":
            need(closed.get("pure_screen") is False and closed.get("presentation_deviation")
                 == "operator_reported_self_in_frame_with_photo_C", "missing mixed observation")
        elif slot == "test-screen-08":
            need("pure_screen" in closed and closed["pure_screen"] is None
                 and closed.get("presentation_deviation") == "operator_reports_possible_self_in_frame"
                 and closed.get("actual_presentation") == "unconfirmed", "missing uncertainty")
        else:
            need(closed["status"] == screen.CONFLICT and closed.get("evaluation_eligible") is False
                 and closed.get("actual_presentation") == "unconfirmed", "missing source conflict")
    else:
        need(app_label == LABELS[group] and closed["status"] == "recorded"
             and not {"presentation_deviation", "actual_presentation", "pure_screen"}.intersection(closed),
             "unexpected source or exception")
        app, observation = group, "session_attested_no_reported_deviation"
        presentation, gate = group, "fixed_replay_candidate"
        if slot == "test-known-17":
            gate = "pending_v4_approval"
    return dict(planned=group, app_selected=app, field_observation=observation,
                source_qualification=presentation, analysis=gate)


def track(ids, quarantined, record):
    for key in ("attempt", "file_id"):
        value = record[key]
        need(value not in quarantined and value not in ids, "unassigned or duplicate runtime ID")
        ids.add(value)


def coverage(times, end, observation):
    # Time-only projection of the frozen identity_sequence.evaluate coverage predicate.
    limit, gap = observation["window_ms"], observation["max_gap_ms"]
    need(all(0 <= t <= limit for t in times) and all(a < b for a,b in zip(times,times[1:]))
         and (not times or times[-1] <= end), "out-of-window or invalid time order")
    return (end < limit or not times or times[0] > gap or limit-times[-1] > gap
            or any(b-a > gap for a,b in zip(times,times[1:])))


def verify_files(root, plan, closed, inventory, cfg, models):
    fid = closed["file_id"]
    parts = {a:(root/a/(fid+".json")).read_bytes() for a in ("scores", "maps", "truth")}
    hashes = {a:digest(raw) for a, raw in parts.items()}
    need(hashes == dict(scores=inventory["scores/"+fid], maps=inventory["maps/"+fid],
                        truth=closed["truth_sha256"]), "sealed file SHA")
    cap, mapping, truth = (json.loads(parts[a]) for a in ("scores", "maps", "truth"))
    validate_capture(cap)
    bind = cfg["binding"]
    need(cap["contract_revision"] == 2 and cap["device"] == bind["device"]
         and cap["alignment"] == bind["alignment"] and truth["protocol"] == PIN
         and truth["slot"] == plan and truth["template_version"] == bind["template_version"] == 8,
         "capture origin")
    for key in ("camera_session", "attempt", "file_id"):
        need(truth[key] == cap[key] == closed[key], "sidecar runtime ID")
    need(mapping["schema"] == "m4-candidate-map-v1" and mapping["camera_session"] == cap["camera_session"]
         and cap["session"] == cap["camera_session"] and len(mapping["candidates"]) <= 1
         and all(digest(v.encode()) == bind["template_id_sha256"] for v in mapping["candidates"].values()),
         "mapping origin")
    expected={"m3/spec.json":"scrfd_500m_kps","m4/edgeface_xxs.json":"edgeface_xxs","m4/minifas_v2.json":"minifas_v2"}
    need(set(cap["assets"]) == set(expected), "asset set")
    for path, mid in expected.items():
        spec = cap["assets"][path]
        need((spec["id"],spec["weight_sha256"],spec["onnx_sha256"])
             == (mid,models[mid]["sha256"],models[mid]["converted_onnx_sha256"]), "locked model")
    for row in cap["rows"]:
        if row["outcome"] == "MODEL_RESULT":
            need(row["template_version"] == 8 and row["config_version"] == "unconfigured"
                 and row["candidates"] in (0,1) and (row["top_candidate"] is None
                 or row["top_candidate"] in mapping["candidates"]), "model row binding")
    entry = dict(slot=plan["slot"], status=closed["status"], **source_gate(plan, cap["label"], closed),
                 sha256=hashes, session_plan=plan["session_plan"], no_decision="not_evaluated")
    rows = cap["rows"]
    view = None
    if plan["slot"] == "supp-known-34":
        witness = json.loads((root/"witness"/(plan["slot"]+".json")).read_bytes())
        view, boundary = review(parts["scores"],expected_sha=hashes["scores"],closed=closed,
                                plan=plan,mapping=mapping,truth=truth,witness=witness)
        need(boundary == closed["window_review"] and len(rows) == 36 and boundary["window_rows"] == 35,
             "supplement boundary")
        entry["boundary"] = boundary
        rows = json.loads(view)["rows"]
    entry.update(row_count=len(rows), technical_error_frames=sum(r["outcome"] in ("MODEL_ERROR","INPUT_ERROR") for r in rows),
                 truncated=coverage([r["time_ms"] for r in rows],cap["capture_end_ms"],cfg["observation"]))
    return entry, view


def qualify():
    protocol,cfg,_ = load_protocol(PIN)
    lock = (ROOT/"docs/models/model-lock.json").read_bytes()
    need(digest(lock)==cfg["binding"]["model_lock_sha256"], "model lock")
    models = {m["id"]:m for m in json.loads(lock)["models"]}
    apk = ROOT/"app/build/outputs/apk/debug/app-debug.apk"
    need(digest(apk.read_bytes())==cfg["binding"]["apk_sha256"], "APK SHA")
    final = json.loads((screen.EV/"collection-close.json").read_bytes())
    plans = protocol["slots"] + supplement.plan["session_slots"][0]
    by_slot = {s["slot"]:s for s in plans}
    entries, used = {}, set()
    base, ids, _ = owner.historical()
    old = audit(owner.PRIVATE)
    journal = history(owner.PRIVATE)[0]
    old_records = [r["data"] for r in journal if r["event"]=="closed"]
    segments = [(owner.PRIVATE,old_records,old["inventory"])]
    manifests = []
    order_sha = supplement.plan["parent_order"]
    prior_head = owner.HEAD
    for mod, order, pin in ((owner_resume,owner.approved(order_sha),order_sha),
                            (supplement,supplement.plan,supplement.SUPPLEMENT_SHA),
                            (unknown,unknown.plan,unknown.ORDER_SHA),(screen,screen.plan,screen.ORDER_SHA)):
        parents=dict(order_sha256=pin,protocol=PIN,old_head=mod.HEAD,old_inventory=mod.HOLD,
                     field_extension=owner.verify_extension())
        if mod is not owner_resume:
            need(mod.HEAD==prior_head and digest(packed(base))==mod.HOLD,"parent checkpoint")
        state,records = mod.verify_segment(order,parents,base,ids)
        mod.verify_segment(order,parents,base,ids,state["inventory"])
        need(state["active"] is None, "open segment")
        segments.append((mod.SEG,records,state["inventory"]))
        manifests.append(dict(order_sha256=pin,head=state["head"]))
        ids.update(state.get("quarantine_ids",set()))
        for r in records:
            if "file_id" in r:
                ids.update(r[k] for k in ("file_id","attempt","camera_session"))
        base, prior_head = state["inventory"],state["head"]
    need(prior_head==final["screen_ledger_head"] and digest(packed(base))==final["device_inventory_sha256"],
         "final seal")
    assigned = {r["file_id"] for _,records,_ in segments for r in records if "file_id" in r}
    quarantine = {key.split("/")[1] for key in base} - assigned
    need(len(quarantine)==2 and len(base)==178, "unassigned inventory")
    view = None
    for root, records, inv in segments:
        for r in records:
            slot = r["slot"]
            need(slot in by_slot and slot not in entries, "duplicate or unknown slot")
            if "file_id" not in r:
                need(slot=="test-known-12" and r["status"]=="start_unknown", "unexpected absent evidence")
                entries[slot] = empty_entry(by_slot[slot],r["status"])
                continue
            track(used,quarantine,r)
            entries[slot], maybe_view = verify_files(root,by_slot[slot],r,inv,cfg,models)
            if maybe_view is not None:
                view = maybe_view
    need(set(by_slot)-set(entries)==UNREGISTERED and view is not None, "unregistered roster")
    for slot in UNREGISTERED:
        entries[slot]=empty_entry(by_slot[slot],"unregistered")
    roster = [entries[s["slot"]] for s in plans]
    return dict(schema="m4-blind-eligibility-v1",protocol_sha256=PIN,
                config_sha256=protocol["config_sha256"], apk_sha256=cfg["binding"]["apk_sha256"],
                model_lock_sha256=digest(lock), segments=manifests,
                last_inventory_sha256=digest(packed(base)), unassigned_pairs=[
                    {a:base[a+"/"+fid] for a in ("scores","maps")} for fid in sorted(quarantine)],
                primary=roster[:90],supplement=roster[90:],real_outcomes_computed=False),view


def empty_entry(plan,status):
    return dict(slot=plan["slot"],planned=plan["group"],status=status,analysis="no_capture",
                app_selected=None,field_observation=status,source_qualification=None,
                technical_error_frames=None,truncated=None,no_decision="not_applicable")


def replay_input(manifest_bytes, frozen_sha, slot, source_bytes):
    """Qualify one future replay input; requires the separate trusted manifest pin."""
    need(digest(manifest_bytes) == frozen_sha, "eligibility freeze SHA")
    manifest = json.loads(manifest_bytes)
    need(manifest["protocol_sha256"] == PIN, "wrong protocol")
    matches = [row for row in manifest["primary"] + manifest["supplement"] if row["slot"] == slot]
    need(len(matches) == 1, "missing or duplicate slot")
    row = matches[0]
    need(row["analysis"] == "fixed_replay_candidate" and row["status"] == "recorded"
         and row["source_qualification"] == row["planned"] == row["app_selected"],
         "source or adapter not qualified")
    expected = row["boundary"]["view_sha256"] if "boundary" in row else row["sha256"]["scores"]
    need(digest(source_bytes) == expected, "unassigned or wrong replay input")
    return row["source_qualification"]


def preserve(path, data):
    if not path.exists():
        write_once(path,data)
    need(path.read_bytes()==data, "existing immutable output differs")


if __name__ == "__main__":
    report, view = qualify()
    preserve(VIEW,view)
    preserve(EVIDENCE/"eligibility.json",packed(report))
    print("blind SHA/metadata checks passed; 90 planned + 5 supplemental; 2 unassigned pairs")
