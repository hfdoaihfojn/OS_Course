"""Run the eight classroom instrumentation checks on the selected K90, or print their plan."""
import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
RUNNER = "com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner"
CHECKS = (
    ("CourseReplayPageTest", "packagedPageLoadsOfflineAndReturns"),
    ("ClassroomMonitorPageTest", "classroomLayoutKeepsPreviewWhenReadingsExpand"),
    ("ClassroomMonitorPageTest", "snapshotReportsCurrentProcessMemory"),
    ("ClassroomMonitorPageTest", "countsBusyFrameAndClearsOnReopen"),
    ("M3CoordinateTest", "cropRotationAspectAndFrontMirrorAcrossActualPreviewTransform"),
    ("M3CameraRecoveryTest", "injectedListenerFailureThenActualCameraBinding"),
    ("M5dServiceRecoveryTest", "realServiceExitAndCheckedOutputInNewProcess"),
    ("M5dServiceRecoveryTest", "timeoutDiscardsLateResultBeforeFreshInference"),
)
APKS = {"com.faceoslab": "debug/app-debug.apk",
        "com.faceoslab.test": "androidTest/debug/app-debug-androidTest.apk"}


def verdict(output, returncode, klass, method):
    """Only count the named method's raw AndroidJUnitRunner events."""
    codes = []
    fields = {}
    expected = (klass, method)
    final_codes = []
    for line in output.splitlines():
        if line.startswith("INSTRUMENTATION_STATUS: "):
            key, _, value = line.removeprefix("INSTRUMENTATION_STATUS: ").partition("=")
            fields[key] = value
        elif line.startswith("INSTRUMENTATION_STATUS_CODE: "):
            if (fields.get("class"), fields.get("test")) != expected:
                return "INCOMPLETE"
            codes.append(line.split(": ", 1)[1].strip())
            fields = {}
        elif line.startswith("INSTRUMENTATION_CODE: "):
            final_codes.append(line.split(": ", 1)[1].strip())
    if any(code in ("-1", "-2") for code in codes):
        return "FAIL"
    if returncode != 0 or final_codes != ["-1"] or "INSTRUMENTATION_FAILED:" in output:
        return "INCOMPLETE"
    if codes in (["1", "-3"], ["-3"], ["1", "-4"], ["-4"]):
        return "SKIP"
    if codes == ["1", "0"] and re.search(r"^OK \(1 test\)\s*$", output, re.MULTILINE):
        return "PASS"
    return "INCOMPLETE"


def write_summary(folder, data):
    temp = folder / "summary.tmp"
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(folder / "summary.json")


def run(args):
    prefix = [args.adb, "-s", args.serial]
    def adb(*command, timeout=30):
        return subprocess.check_output(prefix + list(command), timeout=timeout).decode("utf-8", "replace").strip()

    folder = ROOT / ".local" / ("k90-check-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])
    folder.mkdir(parents=True)
    print(folder, flush=True)
    data = {"installed_sha256": {}, "tests": {f"{c}#{m}": "NOT_RUN" for c, m in CHECKS}}
    write_summary(folder, data)
    try:
        if adb("shell", "getprop", "ro.product.model") != "25102RKBEC":
            raise ValueError("Selected device is not the project K90")
        for package, relative in APKS.items():
            installed = adb("shell", "pm", "path", package)
            match = re.fullmatch(r"package:(/[\w./=+~-]+)", installed)
            if not match:
                raise ValueError(f"Expected one installed APK for {package}")
            digest = hashlib.sha256((args.apk_root / relative).read_bytes()).hexdigest()
            if adb("shell", "sha256sum", match[1]).split()[0] != digest:
                raise ValueError(f"Installed APK differs from {relative}")
            data["installed_sha256"][package] = digest

        for klass, method in CHECKS:
            case = f"{klass}#{method}"
            options = []
            if klass == "M3CameraRecoveryTest":
                if not args.wall_ready:
                    data["tests"][case] = "SKIP"
                    data["wall_skip_reason"] = "Operator did not select the empty-wall camera test"
                    write_summary(folder, data)
                    continue
                options = ["-e", "cameraWallReady", "true"]
            if klass == "M5dServiceRecoveryTest":
                options = ["-e", "m5dFault", "true"]
                device_second = adb("shell", "date", "+%s")
                if not device_second.isdigit():
                    raise ValueError("Could not determine device time for recovery logs")
            full = "com.faceoslab." + klass
            command = prefix + ["shell", "am", "instrument", "-w", "-r", *options,
                                "-e", "class", f"{full}#{method}", RUNNER]
            log = folder / f"{method}.txt"
            data["tests"][case] = "INCOMPLETE"
            write_summary(folder, data)
            with log.open("wb") as stream:
                result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
            state = verdict(log.read_text("utf-8", errors="replace"), result.returncode, full, method)
            data["tests"][case] = state
            write_summary(folder, data)
            print(case, state, flush=True)
            if state == "INCOMPLETE":
                break  # The runner may still be active on the phone.
            if klass == "M5dServiceRecoveryTest":
                logs = adb("logcat", "-d", "-T", device_second + ".000", "-v", "epoch",
                           "FaceOSRecovery:I", "FaceOSPool:I", "*:S")
                (folder / f"{method}-logcat.txt").write_text(logs, encoding="utf-8")
                if method.startswith("realServiceExit"):
                    exits = adb("shell", "dumpsys", "activity", "exit-info", "com.faceoslab")
                    (folder / "exit-info.txt").write_text(exits, encoding="utf-8")
            if klass == "M5dServiceRecoveryTest" and state == "PASS":
                receipt = "m5d-recovery.txt" if method.startswith("realServiceExit") else "m5d-timeout.txt"
                content = adb("exec-out", "run-as", "com.faceoslab", "cat", "files/" + receipt)
                (folder / receipt).write_text(content, encoding="utf-8")
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        data["error"] = str(error)
    finally:
        write_summary(folder, data)
    if "error" in data:
        print(data["error"])
    return int("error" in data or any(s != "PASS" for s in data["tests"].values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", action="store_true", help="execute on the selected physical device")
    cli.add_argument("--serial")
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--apk-root", type=Path, default=ROOT / "app/build/outputs/apk")
    cli.add_argument("--wall-ready", action="store_true", help="front camera points at an empty wall")
    args = cli.parse_args()
    if not args.run:
        print("\n".join(f"{c}#{m}" for c, m in CHECKS))
    elif not args.serial:
        cli.error("--run requires --serial")
    else:
        raise SystemExit(run(args))
