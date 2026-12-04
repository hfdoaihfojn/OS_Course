"""Pinned, synthetic-only 16 KiB diagnostic. The page check precedes every install."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / ".local/runtime-16k/tested-1.25.1/app-cameraLab.apk"
TEST = ROOT / "app/build/outputs/apk/androidTest/cameraLab/app-cameraLab-androidTest.apk"
PINS = ("527acadca89bbe00fd190b4297c13876fd9d72ef49ed3a8e84109669f42363e1",
        "4d711628bc58db1ab0789f0ef6930075d9afeaf587e8e9d7f1c7b15427e6f818")
PACKAGE = "com.faceoslab.diagnostic"
CASES = [
    ("M4FrozenDiagnosticTest#syntheticParityOnDevice", "parity"),
    ("M4FrozenDiagnosticTest#isolatedPipelineWithRealModelsAndNoEnrollment", "pipeline"),
    ("ipc.CameraIpcTest#localSynthetic", "local"),
    ("ipc.CameraIpcTest#remoteSyntheticAndInflightStop", "remote"),
    ("M3ReliabilityTest#stopStartInvalidatesTextAndRejectsOldGeneration", "lifecycle"),
]

def check_target(page, abi):
    if page.strip() != "16384":
        raise ValueError("page gate blocked: " + page.strip())
    if abi.strip() not in {"arm64-v8a", "x86_64"}:
        raise ValueError("unsupported test ABI: " + abi.strip())

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("adb", "serial", "out"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    adb = [a.adb, "-s", a.serial]
    def run(name, cmd, timeout=360):
        # Device serial is unnecessary in externally shared command records.
        display = ["<device>" if word == a.serial else word for word in cmd]
        with (out / "commands.jsonl").open("a", encoding="utf-8") as log:
            try:
                r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, timeout=timeout)
            except subprocess.TimeoutExpired as err:
                (out / (name + ".txt")).write_bytes(err.stdout or b"")
                print(json.dumps([name, display, "timeout"]), file=log)
                raise
            (out / (name + ".txt")).write_bytes(r.stdout)
            print(json.dumps([name, display, r.returncode]), file=log)
        r.check_returncode()
        return r.stdout.decode(errors="replace").strip()
    page = run("page", adb + ["shell","getconf","PAGE_SIZE"])
    abi = run("abi", adb + ["shell","getprop","ro.product.cpu.abi"])
    run("android", adb + ["shell","getprop","ro.build.version.release"])
    check_target(page, abi)
    for artifact, pin in zip((APP, TEST), PINS):
        if hashlib.sha256(artifact.read_bytes()).hexdigest() != pin:
            raise ValueError("artifact differs from verified pair: " + artifact.name)
    run("m2", [sys.executable, "tools/m2/run_android.py", "--camera-lab",
               "--diagnostic-app", str(APP), "--diagnostic-output", str(out / "m2"),
               "--adb", a.adb, "--serial", a.serial], 900)
    for case, name in CASES:
        log = run(name, adb + ["shell","am","instrument","-w","-e","class",
                   "com.faceoslab." + case, PACKAGE + ".test/androidx.test.runner.AndroidJUnitRunner"])
        if not re.search(r"(?m)^OK \(1 test\)\s*$", log):
            raise RuntimeError("instrumentation did not complete: " + name)
        if name == "remote":
            run("slot-events", adb + ["exec-out","run-as",PACKAGE,"cat","files/camera-synthetic-events.json"])
    print("PASS", abi, page, "isolated diagnostic only")

if __name__ == "__main__":
    main()
