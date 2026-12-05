"""Read K90 numerical field receipts into the ignored private directory and summarize by attempt."""
import argparse
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".local/private-data/e1-paired-field-v1"
REMOTE = "no_backup/e1-paired-field-v1"
SCENES = ("SELF", "UNKNOWN", "SCREEN")
POLICY = "bf43e4c071c92abbf429e5daba1c42a6648f15ae80ba85729c354c946a07e35b"
POLICY_STATES = {"MATCH", "UNKNOWN", "ATTACK_SUSPECTED", "INSUFFICIENT", "UNCERTAIN"}
OTHER_STATES = {"NO_FACE", "MULTIPLE_FACES", "QUALITY_REJECT", "MODEL_ERROR"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(record, name):
    require(set(record) == {"schema", "id", "scene", "template_version", "policy", "reason", "duration_ms", "rows"}, "header fields")
    require(record["schema"] == "e1-field-v1" and UUID(record["id"]).version == 4
            and name == str(UUID(record["id"])) + ".json", "attempt identity")
    require(record["scene"] in SCENES and record["policy"] == POLICY, "scenario/policy")
    require(type(record["template_version"]) is int and record["template_version"] > 0, "template revision")
    require(record["reason"] in {"STARTED","WINDOW_COMPLETE","NO_FRAMES","MANUAL_STOP","PAGE_STOP","PAIR_INVALID"}, "stop reason")
    rows, duration = record["rows"], record["duration_ms"]
    require(isinstance(rows,list) and type(duration) is int and duration >= 0, "window")
    if record["reason"] == "WINDOW_COMPLETE":
        require(duration >= 15000 and rows, "incomplete timed window")
    if record["reason"] in {"STARTED","NO_FRAMES"}:
        require(not rows, "unexpected rows")
    previous = -1
    for index, row in enumerate(rows, 1):
        ms = row["elapsed_ms"]
        require(row["frame"] == index and type(ms) is int and previous <= ms < 15000 and 0 <= ms <= duration, "frame timing")
        previous = ms
        if "error" in row:
            require(set(row) == {"frame","elapsed_ms","error"} and row["error"] in {"INPUT_ERROR","PAIR_INVALID"}, "frame error")
            continue
        require(set(row) == {"frame","elapsed_ms","off","on"}, "pair fields")
        for arm in ("off","on"):
            result = row[arm]
            status = result["state"]
            fields = {"faces","state","pad","cosine"}
            if status == "MODEL_ERROR":
                fields.add("error")
                require(re.fullmatch(r"[A-Za-z0-9_$]{0,100}", result["error"]) is not None, "error class")
            require(set(result) == fields and status in POLICY_STATES | OTHER_STATES, "result fields")
            faces = result["faces"]
            require((type(faces) is int and faces >= 0) or (faces is None and status == "MODEL_ERROR"), "face count")
            if status == "NO_FACE":
                require(faces == 0, status)
            if status == "MULTIPLE_FACES":
                require(faces > 1, status)
            if status in POLICY_STATES | {"QUALITY_REJECT"}:
                require(faces == 1, status)
            for key, lower in (("pad",0),("cosine",-1)):
                value = result[key]
                if status in POLICY_STATES:
                    require(type(value) in (int,float) and math.isfinite(value) and lower <= value <= 1, key)
                else:
                    require(value is None, key)


def pull(adb):
    def call(*args):
        return subprocess.check_output([adb,"-d",*args],timeout=30)
    require(call("shell","getprop","ro.product.model").strip() == b"25102RKBEC", "expected K90")
    files = call("exec-out","run-as","com.faceoslab","ls","-1",REMOTE).decode().splitlines()
    PRIVATE.mkdir(parents=True, exist_ok=True)
    for name in files:
        if not re.fullmatch(r"[a-f0-9-]{36}\.json",name):
            continue
        data = call("exec-out","run-as","com.faceoslab","cat",REMOTE+"/"+name)
        record = json.loads(data)
        validate(record,name)
        if record["reason"] == "STARTED":
            print("unfinished",name)
            continue
        path = PRIVATE / name
        if path.exists():
            require(path.read_bytes() == data, "existing attempt differs: "+name)
        else:
            temp = path.with_suffix(".part")
            temp.write_bytes(data)
            temp.replace(path)


def records(directory):
    for path in sorted(directory.glob("*.json")):
        record = json.loads(path.read_bytes())
        validate(record, path.name)
        yield record


def attempt_summary(r):
    rows = r["rows"]
    pairs = [x for x in rows if "error" not in x]
    item = {k:r[k] for k in ("id","scene","template_version","reason","duration_ms")}
    item.update(frames=len(rows), input_or_pair_errors=len(rows)-len(pairs),
                state_disagreements=sum(x["on"]["state"] != x["off"]["state"] for x in pairs),
                face_count_disagreements=sum(x["on"]["faces"] != x["off"]["faces"] for x in pairs))
    for arm in ("off","on"):
        states = Counter(x[arm]["state"] for x in pairs)
        item[arm] = dict(states=dict(states), ever_matched=states["MATCH"]>0,
                         ever_stable_live=bool(states["MATCH"]+states["UNKNOWN"]+states["UNCERTAIN"]),
                         ever_attack=states["ATTACK_SUSPECTED"]>0, ever_unknown=states["UNKNOWN"]>0)
    return item


def summarize(directory):
    return [attempt_summary(r) for r in records(directory)]


def group_summary(attempts):
    """Summarize a single scenario and template revision, with timed windows as the denominator."""
    stops = Counter(r["reason"] for r in attempts)
    complete = [r for r in attempts if r["reason"] == "WINDOW_COMPLETE"]
    items = [attempt_summary(r) for r in complete]
    flags = ("ever_matched", "ever_stable_live", "ever_attack", "ever_unknown")
    result = {
        "local_stop_reasons": dict(stops), "complete_attempts": len(complete),
        "frames": sum(x["frames"] for x in items),
        "row_errors": sum(x["input_or_pair_errors"] for x in items),
        "state_disagreements": sum(x["state_disagreements"] for x in items),
        "face_count_disagreements": sum(x["face_count_disagreements"] for x in items),
    }
    for arm in ("off", "on"):
        states = Counter()
        for x in items:
            states.update(x[arm]["states"])
        outcomes = {flag: sum(x[arm][flag] for x in items) for flag in flags}
        outcomes["neither_live_nor_attack"] = sum(
            not (x[arm]["ever_stable_live"] or x[arm]["ever_attack"]) for x in items)
        result[arm] = {"frame_states": dict(states), "attempt_outcomes": outcomes}

    pairs = [row for r in complete for row in r["rows"] if "error" not in row]
    for field in ("pad", "cosine"):
        values = [(row["off"][field], row["on"][field]) for row in pairs]
        deltas = [abs(a - b) for a, b in values if a is not None and b is not None]
        result[field] = {
            "both_available": len(deltas),
            "one_available": sum((a is None) != (b is None) for a, b in values),
            "neither_available": sum(a is None and b is None for a, b in values),
            "nonzero_differences": sum(delta > 0 for delta in deltas),
            "max_abs_difference": max(deltas, default=None),
        }
    return result


def grouped(directory):
    batches = {}
    for r in records(directory):
        batches.setdefault((r["scene"], r["template_version"]), []).append(r)
    return {
        "missing_scenes": [s for s in SCENES if not any(key[0] == s for key in batches)],
        "groups": [
            {"scene": scene, "template_version": version, **group_summary(attempts)}
            for (scene, version), attempts in sorted(batches.items())
        ],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pull",action="store_true")
    cli.add_argument("--adb",default="adb")
    cli.add_argument("--grouped", action="store_true", help="aggregate local receipts by scene and template version")
    args = cli.parse_args()
    if args.pull:
        pull(args.adb)
    print(json.dumps(grouped(PRIVATE) if args.grouped else summarize(PRIVATE),ensure_ascii=False,indent=2))
