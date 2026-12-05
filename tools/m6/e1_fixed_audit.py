"""Recompute E1 preflight comparisons from the two diagnostic result archives."""
import argparse
import hashlib
import json
import tarfile
from contextlib import ExitStack
from pathlib import Path

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def comparison(reference, actual, suite):
    require(reference.shape == actual.shape, "Shape mismatch")
    require(np.isfinite(reference).all() and np.isfinite(actual).all(), "Nonfinite value")
    delta = np.abs(actual.astype(np.float64) - reference)
    bound = suite["atol"] + suite["rtol"] * np.abs(reference.astype(np.float64))
    return {"max_abs": float(delta.max()), "violations": int(np.count_nonzero(delta > bound))}


def audit(assets, archives):
    suite_bytes = (assets / "suite.json").read_bytes()
    require(digest(suite_bytes) == "8c6e716ecf9252dbe4bab5d4b959943074e62046a4a01eeb00ee23a42a99f564", "Suite hash")
    suite = json.loads(suite_bytes)
    for model in suite["models"]:
        require(digest((assets / (model["id"] + ".onnx")).read_bytes()) == model["onnx_sha256"], model["id"])
    arms = ["NO_OPT", "ALL_OPT"]
    reports = {}
    for arm in arms:
        r = json.load(archives[arm].extractfile("android-report.json"))
        require(r["all_pass"] and r["e1_scrfd_graph"] == arm and r["ort"] == "1.20.0" and r["intra"] == 1, arm)
        require([m["id"] for m in r["models"]] == [m["id"] for m in suite["models"]], arm + " models")
        for m in r["models"]:
            require(m["pass"] and m["reload_count"] == 8 and m["repeat_run_count"] == 10, m["id"])
            cases = [c["id"] for c in suite["cases"] if c["model"] == m["id"]]
            require([c["case"] for c in m["cases"]] == cases, m["id"] + " cases")
        reports[arm] = r
    result = []
    for case in suite["cases"]:
        require(digest((assets / case["input_file"]).read_bytes()) == case["input_sha256"], case["id"])
        for i, output in enumerate(case["outputs"]):
            data = (assets / output["file"]).read_bytes()
            require(digest(data) == output["sha256"], output["file"])
            ref = np.frombuffer(data, dtype="<f4").reshape(output["shape"])
            row = {"case": case["id"], "output": output["name"], "elements": ref.size}
            values = {}
            for arm in arms:
                member = case["id"] + "__out" + str(i) + ".f32"
                values[arm] = np.frombuffer(archives[arm].extractfile(member).read(), dtype="<f4").reshape(ref.shape)
                row[arm] = comparison(ref, values[arm], suite)
            row["paired"] = comparison(values[arms[0]], values[arms[1]], suite)
            result.append(row)
    positive = {}
    for arm in arms:
        model = next(m for m in reports[arm]["models"] if m["id"] == "scrfd_500m_kps")
        require([c["decoded_faces"] for c in model["cases"]] == [0, 0, 0], arm + " decode")
        positive[arm] = model["positive_fixture"]
    decoded = {}
    for key, size in [("score", 1), ("box", 4), ("points", 10)]:
        a, b = (np.atleast_1d(positive[arm][key]) for arm in arms)
        require(a.size == b.size == size, key)
        decoded[key] = comparison(a, b, suite)
    passed = all(row[k]["violations"] == 0 for row in result for k in arms + ["paired"])
    return {"pass": passed and all(v["violations"] == 0 for v in decoded.values()),
            "positive_fixture": positive, "decoded_comparison": decoded, "outputs": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    frozen = json.loads(args.manifest.read_bytes())
    with ExitStack() as stack:
        archives = {}
        for arm in ("NO_OPT", "ALL_OPT"):
            path = args.raw / (arm + ".tar.gz")
            require(digest(path.read_bytes()) == frozen["runs"][arm]["archive_sha256"], arm + " archive hash")
            archives[arm] = stack.enter_context(tarfile.open(path))
        result = audit(args.assets, archives)
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(0 if result["pass"] else 1)
