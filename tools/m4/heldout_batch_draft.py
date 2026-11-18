"""Offline schedule amendment preparation only. No device access, field writes or score replay."""
import json
from itertools import groupby

from field_collect import PRIVATE, verify_extension
from field_ledger import PIN, audit, classify, digest, history, need
from heldout_blind_v2 import EV, first_group, inspect_file
from heldout_admission_v2 import RowConflict
from heldout_protocol import ROOT, load_protocol

HEAD = "b9da5f824c35d2f1aed9a55b9ed002ee05d83d933d5858a2ee470481ca1b5a7c"
HOLD = "a6df51541b10ae20369158c0de7481fbc950131550abffeb723486add58a1648"
ADAPTER = "b362a95843446a6c930a59a5a0e1daaec799ae11f15ebc33b0d75963ea91cbcc"
PAUSE = EV/"registered-pause-slot09.json"
INVENTORY = EV/("unassigned-hold-"+HOLD[:12]+".json")


def proposal():
    protocol, _, _ = load_protocol(PIN)
    slots = protocol["slots"]
    sessions = []
    for group in ("unknown", "screen"):
        selection = [s for s in slots if s["group"] == group]
        blocks = [list(block) for _, block in groupby(selection, key=lambda s:s["session_plan"])]
        need(len(blocks) == 6 and all(len(b) == 5 for b in blocks), "incomplete frozen session")
        sessions.extend(blocks)
    return dict(schema="m4-heldout-order-draft-v1", status="draft-awaiting-confirmation",
                capture_authorized=False, base="40281996fc410a0eafdf344172d3116f7e9a0c9e",
                parent_protocol_sha256=PIN, adapter_sha256=ADAPTER, parent_journal_head=HEAD,
                private_inventory_commitment=HOLD, pause_record_sha256=digest(PAUSE.read_bytes()),
                unassigned_record_sha256=digest(INVENTORY.read_bytes()), original_denominator=90,
                previous_registered=[s["slot"] for s in slots[:9]],
                blocked_registered_slot=slots[8]["slot"], unregistered_interrupted_slot=slots[9]["slot"],
                known_not_scheduled=[s["slot"] for s in slots[9:] if s["group"]=="known"],
                unassigned_pairs_outside_roster=1, session_slots=sessions)


def validate_draft(candidate):
    need(candidate == proposal(), "draft differs from frozen slots, scope, order or baseline")


def verify_local_baseline():
    """Only digest/metadata checks. Quarantined raw payloads are never decoded."""
    state = audit(PRIVATE)
    receipts, head = history(PRIVATE)
    need(head == HEAD and len(receipts) == 47 and state["cursor"] == 9 and state["active"] is None,
         "old field journal changed")
    pause = json.loads(PAUSE.read_bytes())
    hold = json.loads(INVENTORY.read_bytes())
    need(pause["head"] == hold["ledger_head"] == head and not pause["session2_sealed"]
         and pause["slots"][-1]["slot"] == "test-known-09" and pause["slots"][-1]["blind_check"] == "blocked",
         "old partial session")
    need(digest((EV/"adapter.json").read_bytes()) == ADAPTER and
         json.loads((EV/"adapter.json").read_bytes())["field_extension"] == verify_extension(), "admission version")
    for name, sha in json.loads((EV/"adapter.json").read_bytes())["source_sha256_lf"].items():
        need(digest((ROOT/name).read_bytes().replace(b"\r\n",b"\n")) == sha, "adapter source changed")
    need(first_group()["passed"], "first session audit")
    closed=[r["data"] for r in receipts if r["event"]=="closed"]
    plans=load_protocol(PIN)[0]["slots"]
    for index in range(5,9):
        try:
            inspect_file(closed[index],plans[index],state["inventory"])
        except RowConflict as err:
            need(index==8 and err.index==2 and str(err)=="unapproved sentinel event/target",
                 "different historical conflict")
        else:
            need(index!=8,"original rejection no longer reproduced")
    need(hold["private_inventory_commitment"] == HOLD, "hold manifest")
    folder = PRIVATE/"deviations"/("after-"+head[:16])
    raw = (folder/(HOLD+".json")).read_bytes()
    need(digest(raw) == HOLD, "private inventory SHA")
    inv = json.loads(raw)
    prior = state["inventory"]
    full = inv["device_inventory"]
    fid = classify(prior, full, "saved")
    extra = set(full) - set(prior)
    need(inv["head"] == head and len(prior)==18 and len(full)==20 and
         extra == set(inv["delta"]) == {"scores/"+fid,"maps/"+fid}, "quarantine accounting")
    for key in extra:
        area, name = key.split("/")
        need(digest((folder/area/(name+".json")).read_bytes()) == full[key], "quarantine backup SHA")
    need(sorted(full[k] for k in extra)==sorted(hold["anonymous_sha256"]), "public quarantine digest")
    return dict(registered=9, admitted=8, blocked=1, slot_10_preregistered=False,
                historical_receipts=47, private_pairs_verified=10, unassigned_pairs=1,
                parent_journal_head=head, inventory_commitment=HOLD, device_rechecked=False, scored=False)


def check_planned_step(draft, index, plan, before, after, report):
    """Check order and full inventory delta, including the historical quarantined pair."""
    slots=[s for block in draft["session_slots"] for s in block]
    need(0 <= index < len(slots) and slots[index] == plan, "unregistered or out-of-order slot")
    return classify(before, after, report)
