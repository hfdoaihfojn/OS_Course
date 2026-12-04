"""Local-only evaluation of the specific 2026-12-04 approved held-out freeze."""
import json
from collections import Counter
from statistics import median

import heldout_eligibility as gate
from calibration import replay_pad
from calibrate_sequences import encoded
from field_ledger import digest, history, need, packed, PIN
from heldout_protocol import ROOT, load_protocol
from replay_identity_capture import capture_binding, replay
from replay_pilot import sequence

FREEZE_SHA = "ba2389277c2a9096c5c8491cb205813d61733a551aeaccd7a9083ff820623d80"
DEST = ROOT / "docs/evidence/m4/independent-evaluation-20261204"
PRIVATE = gate.owner.PRIVATE.parent / "independent-evaluation-20261204"


def load_approved_inputs():
    frozen = (gate.EVIDENCE/"freeze.json").read_bytes()
    need(digest(frozen) == FREEZE_SHA, "eligibility approval parent")
    pins = json.loads(frozen)["file_sha256"]
    for name, pin in pins.items():
        raw = (ROOT/name).read_bytes()
        if name.endswith(".py"):
            raw = raw.replace(b"\r\n", b"\n")
        need(digest(raw) == pin, "frozen dependency changed: "+name)
    manifest, view = gate.qualify()
    raw = packed(manifest)
    manifest_pin = pins[(gate.EVIDENCE/"eligibility.json").relative_to(ROOT).as_posix()]
    need(digest(raw) == manifest_pin and view == gate.VIEW.read_bytes(), "blind qualification drift")
    return manifest, raw, manifest_pin


def approved_group(row, raw, manifest, pin):
    if row["slot"] == "test-known-17":
        # The user approved precisely the v4 error-preserving input rechecked by qualify().
        need(digest(manifest) == pin and row in json.loads(manifest)["primary"]
             and row["analysis"] == "pending_v4_approval" and row["status"] == "recorded"
             and row["planned"] == row["app_selected"] == row["source_qualification"] == "known"
             and row["technical_error_frames"] == 1 and row["row_count"] == 19 and row["truncated"]
             and digest(raw) == row["sha256"]["scores"], "slot 17 approval scope")
        return "known"
    return gate.replay_input(manifest, pin, row["slot"], raw)


def evaluate_one(raw, mapping, truth, group, cfg):
    cap = json.loads(raw)
    known = group != "unknown"
    expected = cfg["binding"]["template_id_sha256"] if known else None
    need(truth["template_id_sha256"] == expected and truth["identity_label"] == ("known" if known else "unknown"),
         "sealed truth mismatch")
    # Match in the same hash domain as the sealed truth. No real template identifier is exported.
    mapping = dict(mapping,candidates={k:digest(v.encode()) for k,v in mapping["candidates"].items()})
    need(all(v == cfg["binding"]["template_id_sha256"] for v in mapping["candidates"].values()),"single template")
    bound_truth = dict(camera_session=truth["camera_session"],attempt=truth["attempt"],
                       template_version=truth["template_version"],expected_template_id=expected,
                       label=truth["identity_label"])
    candidate = cfg["candidate"]
    binding = encoded(dict(schema=1,synthetic_only=False,binding=capture_binding(cap),
                           candidate=dict(candidate,margin=1.0),temporal=cfg["pad"]))
    metrics = replay(raw,binding,digest(binding),mapping,bound_truth,cfg["observation"],
                     assets_sha256=digest(encoded(cap["assets"])))["metrics"]
    pad = replay_pad(sequence(cap),cfg["pad"],candidate["live"],candidate["attack"])
    frames = metrics["frame_counts"]
    photo = group == "screen"
    wrong = metrics["ever_wrong_accept"] or (photo and frames.get("correct_accept",0)>0)
    need(len(pad["events"]) == metrics["observed_frames"] == sum(frames.values()),"frame reconciliation")
    return dict(ever_wrong_accept=wrong,ever_pad_live=pad["ever_live"],ever_pad_attack="attack" in pad["events"],
                unsafe=pad["ever_live"] if photo else wrong,
                stable_correct=group=="known" and metrics["stable_correct"],
                stable_unknown_rejection=group=="unknown" and metrics["stable_unknown_rejection"],
                known_ever_rejected=group=="known" and frames.get("rejected",0)>0,
                no_decision=sum(frames.values())==frames.get("no_decision",0),
                truncated=metrics["truncated"],frame_states=metrics["detailed_frame_counts"],
                observed_frames=metrics["observed_frames"],
                time_to_stable_correct_ms=metrics["time_to_stable_correct_ms"] if group=="known" else None)


def run():
    manifest, manifest_raw, pin = load_approved_inputs()
    cfg = load_protocol(PIN)[1]
    index = {}
    for root in (gate.owner.PRIVATE,gate.owner.SEG,gate.supplement.SEG,gate.unknown.SEG,gate.screen.SEG):
        for event in history(root)[0]:
            r = event["data"]
            if event["event"] == "closed" and "file_id" in r:
                need(r["slot"] not in index, "duplicate receipt")
                index[r["slot"]] = (root,r["file_id"])
    groups = {}
    frame_counts = {}
    latencies = {}
    details = []
    for cohort in ("primary","supplement"):
        for row in manifest[cohort]:
            slot = row["slot"]
            group = row["planned"]
            key = group if cohort == "primary" else "known_supplement"
            total = groups.setdefault(key,Counter())
            total["planned"] += 1
            total[row["status"]] += 1
            detail = dict(slot=slot,cohort=cohort,eligibility=row["analysis"],status=row["status"])
            details.append(detail)
            if row["analysis"] not in ("fixed_replay_candidate","pending_v4_approval"):
                total["not_evaluated"] += 1
                continue
            root,fid = index[slot]
            parts = {a:(root/a/(fid+".json")).read_bytes() for a in ("scores","maps","truth")}
            need({k:digest(v) for k,v in parts.items()} == row["sha256"], "slot file SHA")
            raw = gate.VIEW.read_bytes() if "boundary" in row else parts["scores"]
            need(approved_group(row,raw,manifest_raw,pin)==group,"source group")
            result = evaluate_one(raw,json.loads(parts["maps"]),json.loads(parts["truth"]),group,cfg)
            need(result["truncated"] == row["truncated"] and result["observed_frames"] == row["row_count"],
                 "coverage drift")
            errors = sum(result["frame_states"].get(k,0) for k in ("model_error","input_error"))
            need(errors==row["technical_error_frames"],"technical error reconciliation")
            detail["result"] = result
            total.update(evaluated=1,observed_frames=result["observed_frames"],technical_error_frames=errors)
            for k,v in result.items():
                if type(v) is bool:
                    total[k] += int(v)
            frame_counts.setdefault(key,Counter()).update(result["frame_states"])
            if result["time_to_stable_correct_ms"] is not None:
                latencies.setdefault(key,[]).append(result["time_to_stable_correct_ms"])
    need({k:v["evaluated"] for k,v in groups.items()}==
         dict(known=22,unknown=30,screen=27,known_supplement=5),"presentation totals")
    need(all(t["planned"]==t["evaluated"]+t["not_evaluated"] for t in groups.values()),"denominators")
    photo=groups["screen"]
    result=dict(parent_freeze=FREEZE_SHA, eligibility_sha256=pin, candidate=cfg["candidate"],
                primary_planned=90, primary_evaluated=79, supplementary_planned=5,
                planned_groups=groups, frame_states=frame_counts,
                median_time_to_stable_correct_ms={k:median(v) for k,v in latencies.items()},
                screen_source_sensitivity={k:dict(low_count=photo[k],high_count=photo[k]+3,planned=30)
                                           for k in ("ever_wrong_accept","ever_pad_live")},
                private_details_sha256=digest(packed(details)), unassigned_pairs=2,production_activation=False)
    gate.preserve(PRIVATE/"slots.json",packed(details))
    gate.preserve(DEST/"results.json",packed(result))
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    run()
