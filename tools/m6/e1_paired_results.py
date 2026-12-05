"""Recompute the synthetic paired-result summary from device receipts."""
import hashlib
import json
import math
import struct
import tarfile
from contextlib import ExitStack
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/m6"
HERE = EVIDENCE / "e1-paired-results"
ARMS = ("NO_OPT", "ALL_OPT")
TIMES = {"m5c-drawing": [1000, 1500, 2000], "classroom-blank": [1000],
         "m2-pattern-320": [1000], "m2-pattern-112": [1000]}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def component_checks():
    original = json.loads((EVIDENCE / "e1-graph-preflight/manifest.json").read_bytes())
    suite_path = ROOT / ".local/m2/android-assets/m2/suite.json"
    suite = json.loads(suite_path.read_bytes())
    require(sha(suite_path.read_bytes()) == "8c6e716ecf9252dbe4bab5d4b959943074e62046a4a01eeb00ee23a42a99f564", "suite")
    rows = []
    with ExitStack() as stack:
        archives = []
        for arm in ARMS:
            p = ROOT / ".local/m6-e1-graph-preflight" / (arm + ".tar.gz")
            require(sha(p.read_bytes()) == original["runs"][arm]["archive_sha256"], arm)
            archives.append(stack.enter_context(tarfile.open(p)))
        for case in suite["cases"]:
            if case["model"] not in ("edgeface_xxs", "minifas_v2"):
                continue
            n = 512 if case["model"] == "edgeface_xxs" else 3
            values = [struct.unpack(f"<{n}f", t.extractfile(case["id"] + "__out0.f32").read()) for t in archives]
            require(all(math.isfinite(v) for vector in values for v in vector), case["id"])
            row = {"id": case["id"], "max_abs": max(abs(x-y) for x, y in zip(*values))}
            if n == 3:
                scores = []
                for logits in values:
                    exps = [math.exp(v-max(logits)) for v in logits]
                    scores.append(exps[1]/sum(exps))
                row["live_probabilities"] = scores
            rows.append(row)
    return rows


def compare():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    text = (HERE / "paired.json").read_text(encoding="utf8")
    require(sha(text.encode("utf8")) == manifest["paired_sha256_lf"], "device receipt hash")
    report = json.loads(text)
    require(report["token"] == manifest["token"] and report["ort"] == "1.20.0", "runtime")
    require(manifest["ordinary_before"] == manifest["ordinary_after"], "ordinary app")
    raw = report["rows"]
    expected = [(arm, case, time) for arm in ARMS for case, times in TIMES.items() for time in times]
    require([(r["arm"], r["id"], r["time_ms"]) for r in raw] == expected, "missing/reordered pairs")
    result = []
    for a, b in zip(raw[:len(raw)//2], raw[len(raw)//2:]):
        require(a["rgb_sha256"] == b["rgb_sha256"], "different RGB")
        for r in (a, b):
            executed = r["stages"] == ["PAD_START", "PAD_END", "EMBED_START", "EMBED_END"]
            require(executed or r["stages"] == [], "incomplete stages")
            require(executed == (r["pad"] is not None) == (r["template_cosine"] is not None), "missing result")
        pair = {"id": a["id"], "time_ms": a["time_ms"], "face_counts": [len(r["faces"]) for r in (a,b)],
                "same_stages": a["stages"] == b["stages"], "same_decision": a["decision"] == b["decision"],
                "decisions": [a["decision"], b["decision"]]}
        if pair["face_counts"] == [1, 1]:
            f, g = a["faces"][0], b["faces"][0]
            pair["confidence_diff"] = abs(f["confidence"] - g["confidence"])
            for key in ("points", "box"):
                require(len(f[key]) == len(g[key]) == (10 if key == "points" else 4), key)
                pair[key + "_max_abs"] = max(abs(x-y) for x, y in zip(f[key], g[key]))
        for key in ("pad", "template_cosine"):
            pair[key + "_abs_diff"] = (abs(a[key]-b[key]) if a[key] is not None and b[key] is not None else None)
        result.append(pair)
    return {"unique_rgb": len({r["rgb_sha256"] for r in raw}), "paired_steps": result,
            "earlier_isolated_model_controls": component_checks()}


if __name__ == "__main__":
    print(json.dumps(compare(), ensure_ascii=True, indent=2, allow_nan=False))
