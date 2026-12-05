"""Read K90 numerical field receipts into the ignored private directory and summarize by attempt."""
import argparse
import json
import math
import re
import subprocess
import sys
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
        require(type(row["frame"]) is int and row["frame"] == index and type(ms) is int
                and previous <= ms < 15000 and 0 <= ms <= duration, "frame timing")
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
            print("unfinished",name,file=sys.stderr)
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
        outcomes["both_live_and_attack"] = sum(x[arm]["ever_stable_live"] and x[arm]["ever_attack"] for x in items)
        result[arm] = {"frame_states": dict(states), "attempt_outcomes": outcomes}

    result["paired_attempts"] = {}
    for flag in flags:
        cells = Counter((x["off"][flag], x["on"][flag]) for x in items)
        result["paired_attempts"][flag] = dict(
            both=cells[True, True], off_only=cells[True, False],
            on_only=cells[False, True], neither=cells[False, False])

    pairs = [row for r in complete for row in r["rows"] if "error" not in row]
    counts = [(row["off"]["faces"], row["on"]["faces"]) for row in pairs]
    comparable = [(a, b) for a, b in counts if a is not None and b is not None]
    result["known_face_counts"] = {
        "pairs": len(comparable), "different": sum(a != b for a, b in comparable),
        "unavailable": len(counts) - len(comparable),
    }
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


def pad_window_support(rows, arm):
    """Check necessary score/time evidence. Target continuity was not stored on the phone."""
    counts = Counter()
    history = []
    for row in rows:
        result = row.get(arm, {})
        score = result.get("pad")
        band = ("no_score" if score is None else "live" if score >= 0.95
                else "attack" if score <= 0.20 else "middle")
        counts[band + "_frames"] += 1
        now = row["elapsed_ms"]
        if history:
            prev_time, prev_band = history[-1]
            if not 0 < now - prev_time <= 1500 or prev_band != band:
                history.clear()
        if band in ("attack", "live"):
            history.append((now, band))
            history = history[-3:]
        else:
            history.clear()
        can_support = len(history) == 3 and now - history[0][0] <= 3000
        state = result.get("state")
        decision = ("attack" if state == "ATTACK_SUSPECTED" else "live"
                    if state in {"MATCH", "UNKNOWN", "UNCERTAIN"} else None)
        if can_support:
            counts["eligible_" + band] += 1
        if decision is not None:
            counts["reported_" + decision] += 1
            if not can_support or decision != band:
                counts["unsupported"] += 1
    return counts


def pad_audit(directory):
    batches = {}
    for record in records(directory):
        if record["reason"] != "WINDOW_COMPLETE":
            continue
        for arm in ("off", "on"):
            counts = pad_window_support(record["rows"], arm)
            key = record["template_version"], record["scene"], arm
            group = batches.setdefault(key, Counter())
            group.update(counts)
            group["windows"] += 1
            if not (counts["reported_live"] or counts["reported_attack"]):
                group["undecided_windows"] += 1
                for name, count in counts.items():
                    group["undecided_" + name] += count
    return [dict(template_version=v, scene=scene, arm=arm, unsupported=0) | dict(counts)
            for (v, scene, arm), counts in sorted(batches.items())]


def field_report(summary):
    """Render only aggregate counts. A complete time window can still have no usable model decision."""
    names = {"SELF": "本人真人", "UNKNOWN": "未注册真人", "SCREEN": "屏幕照片"}
    groups = summary["groups"]
    lines = ["# E1 同帧现场对照", ""]
    if not groups:
        return "\n".join(lines + ["尚无已导出的窗口。"])
    for version in sorted({g["template_version"] for g in groups}):
        batch = {g["scene"]: g for g in groups if g["template_version"] == version}
        counts = {s: batch[s]["complete_attempts"] if s in batch else 0 for s in SCENES}
        missing = [f"{names[s]}缺 {3-n} 次" for s, n in counts.items() if n < 3]
        lines += [f"## 模板版本 {version}", "",
                  "完整窗口进度：" + ("，".join(missing) if missing else "三场景均已取得至少三个完整窗口") + "。", "",
                  "| 场景 | 完整／其他本地窗口 | 检测人数分歧／双侧有计数 | 缺人数的配对行 | 状态分歧／配对行 | 输入或配对错误行 |",
                  "|---|---:|---:|---:|---:|---:|"]
        for s in SCENES:
            if s not in batch:
                lines.append(f"| {names[s]} | 0／0 | — | — | — | — |")
                continue
            g = batch[s]
            known = g["known_face_counts"]
            other = sum(g["local_stop_reasons"].values()) - counts[s]
            pairs = g["frames"] - g["row_errors"]
            detection = f"{known['different']}/{known['pairs']}" if known["pairs"] else "—"
            states = f"{g['state_disagreements']}/{pairs}" if pairs else "—"
            lines.append(f"| {names[s]} | {counts[s]}／{other} | {detection} | "
                         f"{known['unavailable']} | {states} | {g['row_errors']} |")
        lines += ["", "| 场景 | 图优化 | 曾匹配 | 全窗未匹配 | 曾判未知 | 曾判真人 | 曾判攻击 | 两者均有 | 两者均无 | 模型错误帧 |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for s in SCENES:
            n = counts[s]
            if not n:
                lines.append(f"| {names[s]} | 开／关 | — | — | — | — | — | — | — | — |")
                continue
            for arm, title in (("off", "关"), ("on", "开")):
                a = batch[s][arm]
                outcomes = a["attempt_outcomes"]
                cells = [f"{outcomes['ever_matched']}/{n}", f"{n-outcomes['ever_matched']}/{n}"]
                cells += [f"{outcomes[k]}/{n}" for k in ("ever_unknown","ever_stable_live","ever_attack",
                                                          "both_live_and_attack","neither_live_nor_attack")]
                lines.append(f"| {names[s]} | {title} | " + " | ".join(cells) +
                             f" | {a['frame_states'].get('MODEL_ERROR', 0)} |")
        lines += ["", "| 同一完整窗口 | 观察事件 | 两侧均有 | 仅关有 | 仅开有 | 两侧均无 |",
                  "|---|---|---:|---:|---:|---:|"]
        for scene, flag, label in (
                ("SELF", "ever_matched", "曾认出本人"), ("UNKNOWN", "ever_matched", "曾误接身份"),
                ("UNKNOWN", "ever_unknown", "曾判未知"), ("SCREEN", "ever_stable_live", "曾判真人"),
                ("SCREEN", "ever_attack", "曾判攻击")):
            if counts[scene]:
                paired = batch[scene]["paired_attempts"][flag]
                values = [str(paired[k]) for k in ("both", "off_only", "on_only", "neither")]
            else:
                values = ["—"] * 4
            lines.append(f"| {names[scene]} | {label} | " + " | ".join(values) + " |")
        lines.append("")
    lines += ["身份与活体以完整 15 秒尝试为分母。一次尝试中出现过相应状态即计一次；同一次可同时进入多列。",
              "本人组匹配表示曾认出本人；未注册者组匹配表示曾误接，屏幕组匹配表示曾接受照片身份。"
              "曾判未知与全窗未能匹配分别解释；证据不足或未检出也可能导致全窗未匹配。"
              "检测人数只比较两侧都有计数的帧，状态比较包含模型错误状态。缺测显示为破折号。"]
    return "\n".join(lines)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pull",action="store_true")
    cli.add_argument("--adb",default="adb")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--grouped", action="store_true", help="aggregate local receipts by scene and template version")
    output.add_argument("--report", action="store_true", help="print an anonymous Markdown comparison with window counts")
    output.add_argument("--pad-audit", action="store_true", help="check continuous score support for reported PAD decisions")
    args = cli.parse_args()
    if args.pull:
        pull(args.adb)
    if args.pad_audit:
        audit = pad_audit(PRIVATE)
        print(json.dumps(audit, indent=2))
        sys.exit(1 if not audit or any(g["unsupported"] for g in audit) else 0)
    elif args.report:
        print(field_report(grouped(PRIVATE)))
    else:
        print(json.dumps(grouped(PRIVATE) if args.grouped else summarize(PRIVATE),ensure_ascii=False,indent=2))
