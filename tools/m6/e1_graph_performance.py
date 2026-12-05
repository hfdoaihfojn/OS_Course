"""Collect or audit the eight fixed-input SCRFD graph-optimization rounds."""
import argparse
import hashlib
import json
import math
import statistics
import subprocess
import time
import uuid
from pathlib import Path


ORDER = ["NO_OPT" if c == "A" else "ALL_OPT" for c in "ABBABAAB"]
CASES = ["scrfd_500m_kps__" + x for x in ("zero", "seeded", "image")]
PKG = "com.faceoslab.diagnostic"
CLASS = "com.faceoslab.E1GraphPerformanceTest"
SUITE_SHA = "8c6e716ecf9252dbe4bab5d4b959943074e62046a4a01eeb00ee23a42a99f564"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt_sha(path):
    return hashlib.sha256(path.read_text(encoding="utf8").encode("utf8")).hexdigest()


def collect(args):
    folder = args.folder
    folder.mkdir(parents=True, exist_ok=False)

    def adb(*parts):
        return subprocess.check_output([args.adb, "-d", *parts], timeout=300).decode().replace("\r", "").strip()

    def installed(pkg):
        path = adb("shell", "pm", "path", pkg).removeprefix("package:")
        check(path.startswith("/data/app/"), pkg)
        return adb("shell", "sha256sum", path).split()[0]

    device = {key: adb("shell", "getprop", key) for key in
              ("ro.product.model", "ro.build.version.release", "ro.product.cpu.abi", "ro.build.fingerprint")}
    page = adb("shell", "getconf", "PAGE_SIZE")
    check(list(device.values())[:3] == ["25102RKBEC", "17", "arm64-v8a"] and page == "4096", "Device mismatch")
    target = installed(PKG)
    check(target == "45c44a8400c1b07c5c3a2da2443bcdedf68a1f5fb009d75b63355a51803e0864", "Preflight APK mismatch")
    check("Success" in adb("install", "-r", "-t", str(args.test_apk)), "Test APK installation failed")
    test_sha = installed(PKG + ".test")
    check(test_sha == sha(args.test_apk), "Installed test SHA mismatch")
    manifest = dict(device=device, page=int(page), diagnostic_apk=target, test_apk=test_sha,
                    ordinary_before=installed("com.faceoslab"), receipt_hash="SHA-256 UTF-8 LF",
                    order=ORDER, rounds=[])
    save(folder / "manifest.json", manifest)
    for index, arm in enumerate(ORDER, 1):
        if index > 1:
            time.sleep(5)
        name = f"round-{index:02}"
        for attempt in range(1, 4):
            token = str(uuid.uuid4())
            text = adb("shell", "am", "instrument", "-w", "-e", "class", CLASS, "-e", "e1_perf_round",
                       str(index), "-e", "e1_token", token, PKG + ".test/androidx.test.runner.AndroidJUnitRunner")
            # Line 111 of the frozen d50c2b4 test is the foreground gate before createSession.
            pre_timer_failure = (test_sha == "6d36b14959375ce0cd3251f080c600885ae31b456ec33440a1500eae505eb559" and
                                 "FAILURES!!!" in text and
                                 "E1GraphPerformanceTest.kt:111)" in text)
            if not pre_timer_failure:
                break
            (folder / f"{name}-preparation-{attempt}.txt").write_text(token + "\n" + text + "\n", encoding="utf8")
            if attempt < 3:
                time.sleep(5)
        (folder / (name + ".txt")).write_text(text + "\n", encoding="utf8")
        check("OK (1 test)" in text and "FAILURES" not in text, name + " instrumentation")
        raw = adb("exec-out", "run-as", PKG, "cat", f"files/e1-perf-{token}.json")
        path = folder / (name + ".json")
        path.write_text(raw + "\n", encoding="utf8")
        r = json.loads(raw)
        check((r["round"], r["arm"], r["token"]) == (index, arm, token), name + " receipt")
        manifest["rounds"].append(dict(token=token, sha256=receipt_sha(path)))
        save(folder / "manifest.json", manifest)
        print(name, arm, "OK", flush=True)
    manifest["ordinary_after"] = installed("com.faceoslab")
    save(folder / "manifest.json", manifest)
    check(manifest["ordinary_before"] == manifest["ordinary_after"], "Ordinary APK mismatch")


def stats(values):
    ordered = sorted(values)
    def percentile(p):
        rank = p * (len(ordered) - 1)
        lo = math.floor(rank)
        return ordered[lo] + (rank - lo) * (ordered[math.ceil(rank)] - ordered[lo])
    return dict(n=len(ordered), mean=statistics.mean(ordered), p50=percentile(.5), p95=percentile(.95))


def audit(args):
    folder = args.folder
    manifest = json.loads((folder / "manifest.json").read_bytes())
    check(manifest["order"] == ORDER and len(manifest["rounds"]) == 8, "Round order")
    check(manifest["ordinary_before"] == manifest["ordinary_after"], "Ordinary APK")
    check(sha(args.suite) == SUITE_SHA, "Suite hash")
    suite = json.loads(args.suite.read_bytes())
    expected = suite["cases"][:3]
    check([c["id"] for c in expected] == CASES, "Case order")
    rows, seen_pids, seen_tokens = [], set(), set()
    arm_runs = {arm: [] for arm in set(ORDER)}
    prior_end = 0
    for i, (arm, entry) in enumerate(zip(ORDER, manifest["rounds"]), 1):
        path = folder / f"round-{i:02}.json"
        check(entry["sha256"] == receipt_sha(path), path.name + " hash")
        r = json.loads(path.read_bytes())
        check((r["round"], r["arm"], r["token"]) == (i, arm, entry["token"]), path.name)
        check(r["pid"] not in seen_pids and r["token"] not in seen_tokens, "Repeated process or token")
        seen_pids.add(r["pid"])
        seen_tokens.add(r["token"])
        check(r["suite_sha256"] == SUITE_SHA and r["model_sha256"] == suite["models"][0]["onnx_sha256"]
              and r["inputs"] == [c["input_sha256"] for c in expected], "Input or model hashes")
        check(r["ort"] == "1.20.0" and r["intra"] == r["inter"] == 1, "ORT configuration")
        check(r["resumed_before"] and r["resumed_after"], "Foreground diagnostic page")
        check(0 < r["load_start_ns"] < r["load_end_ns"] and r["load_start_ns"] - prior_end >= 5_000_000_000,
              "Loading interval or round spacing")
        checks = r["reference_checks"]
        check([c["case"] for c in checks] == CASES and all(c["outputs"] == 9 and c["elements"] == 252000
              and math.isfinite(c["max_abs"]) for c in checks), "Reference checks")
        samples = []
        last = r["load_end_ns"]
        check(len(r["runs"]) == 33, "Run count")
        for j, run in enumerate(r["runs"]):
            check(run["case"] == CASES[j % 3] and run["warmup"] is (j < 3), "Run order or warmup flag")
            check(last <= run["start_ns"] < run["end_ns"], "Overlapping or empty run")
            last = run["end_ns"]
            if j >= 3:
                samples.append((last - run["start_ns"]) / 1e6)
        prior_end = last
        arm_runs[arm].extend(samples)
        rows.append(dict(round=i, arm=arm, load_ms=(r["load_end_ns"]-r["load_start_ns"])/1e6,
                         run_ms=stats(samples), before=r["before"], after=r["after"]))
    arms = {arm: dict(load_ms=stats([r["load_ms"] for r in rows if r["arm"] == arm]),
                      run_ms=stats(arm_runs[arm])) for arm in ("NO_OPT", "ALL_OPT")}
    pairs = []
    for j in range(0, 8, 2):
        a, b = sorted(rows[j:j+2], key=lambda r: r["arm"] != "NO_OPT")
        pairs.append(dict(rounds=[j+1,j+2], load_delta_ms=b["load_ms"]-a["load_ms"],
                          run_delta_ms=b["run_ms"]["mean"]-a["run_ms"]["mean"]))
    save(args.output, dict(rounds=rows, arms=arms, pairs=pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("collect")
    run.add_argument("folder", type=Path)
    run.add_argument("test_apk", type=Path)
    run.add_argument("--adb", default="adb")
    verify = sub.add_parser("audit")
    verify.add_argument("folder", type=Path)
    verify.add_argument("suite", type=Path)
    verify.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "collect":
        collect(args)
    else:
        audit(args)
