import argparse
import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import k90_classroom_check as check


def receipt(klass, method, codes):
    lines = []
    for code in codes:
        lines.extend([f"INSTRUMENTATION_STATUS: class={klass}", f"INSTRUMENTATION_STATUS: test={method}",
                      f"INSTRUMENTATION_STATUS_CODE: {code}"])
    return "\n".join(lines + ["OK (1 test)", "INSTRUMENTATION_CODE: -1"])


class ClassroomCheckTest(unittest.TestCase):
    def test_real_pass_and_failure_even_if_shell_returns_zero(self):
        passing = check.ROOT / "docs/evidence/m3/android-decoder-replay.txt"
        failing = check.ROOT / "docs/evidence/m3/stop-targeted-20261116-191503/instrumentation.txt"
        self.assertEqual(check.verdict(passing.read_text(), 0, "com.faceoslab.M3ReplayTest",
                                       "savedScrfdArraysDecodeOnAndroid"), "PASS")
        self.assertEqual(check.verdict(failing.read_text(), 0, "com.faceoslab.M3ReliabilityTest",
                                       "stopDuringInitializationDoesNotBind"), "FAIL")

    def test_skip_is_distinct_from_unknown_or_aborted(self):
        for codes in ([-3], [1, -3], [1, -4]):
            self.assertEqual(check.verdict(receipt("C", "m", codes), 0, "C", "m"), "SKIP")
        for out in (receipt("C", "wrong", [1, 0]), receipt("C", "m", [1, 0, 0]),
                    receipt("C", "m", [1]), receipt("C", "m", [1, 0]).split("INSTRUMENTATION_CODE")[0],
                    "OK (1 test)"):
            self.assertEqual(check.verdict(out, 0, "C", "m"), "INCOMPLETE")
        self.assertEqual(check.verdict(receipt("C", "m", [1, 0]), 1, "C", "m"), "INCOMPLETE")

    def test_plan_matches_source(self):
        self.assertEqual(len(set(check.CHECKS)), 8)
        for klass, method in check.CHECKS:
            source = check.ROOT / f"app/src/androidTest/java/com/faceoslab/{klass}.kt"
            self.assertRegex(source.read_text(encoding="utf-8"), r"@Test\s+fun\s+" + method + r"\(")

    def exercise(self, *, wall=True, timeout=False, changed=False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            hashes = {}
            for package, name in check.APKS.items():
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_bytes(package.encode())
                hashes[package] = hashlib.sha256(path.read_bytes()).hexdigest()
            def device(cmd, timeout):
                if "getprop" in cmd: return b"25102RKBEC"
                if "pm" in cmd: return f"package:/data/app/{cmd[-1]}".encode()
                if "sha256sum" in cmd:
                    return ("mismatch" if changed else hashes[cmd[-1].split("/")[-1]]).encode()
                if "date" in cmd: return b"1800000000"
                return b"fixture"
            seen = []
            def instrument(cmd, stdout, stderr, **kwargs):
                cls, method = cmd[-2].split("#")
                seen.append(method)
                if timeout: raise subprocess.TimeoutExpired(cmd, 300)
                if cls.endswith("RecoveryTest"):
                    self.assertIn("cameraWallReady" if cls.endswith("M3CameraRecoveryTest") else "m5dFault", cmd)
                stdout.write(receipt(cls, method, [1, 0]).encode())
                return subprocess.CompletedProcess(cmd, 0)
            args = argparse.Namespace(adb="adb", serial="fixture", apk_root=root, wall_ready=wall)
            with patch.object(check, "ROOT", root), patch.object(check.subprocess, "check_output", device), \
                    patch.object(check.subprocess, "run", instrument), patch("builtins.print"):
                code = check.run(args)
            output = next((root/".local").iterdir())
            return code, json.loads((output/"summary.json").read_bytes()), seen, sorted(p.name for p in output.iterdir())

    def test_full_dry_run_and_receipts(self):
        code, report, seen, files = self.exercise()
        self.assertEqual(code, 0)
        self.assertEqual(seen, [m for _, m in check.CHECKS])
        self.assertEqual(set(report["tests"].values()), {"PASS"})
        for name in ("m5d-recovery.txt", "m5d-timeout.txt", "exit-info.txt"):
            self.assertIn(name, files)

    def test_wall_skip_and_interrupted_runner(self):
        code, report, seen, _ = self.exercise(wall=False)
        self.assertEqual((code, len(seen)), (1, 7))
        self.assertEqual(list(report["tests"].values()).count("SKIP"), 1)
        code, report, seen, _ = self.exercise(timeout=True)
        self.assertEqual((code, len(seen)), (1, 1))
        self.assertEqual(list(report["tests"].values()), ["INCOMPLETE"] + ["NOT_RUN"] * 7)

    def test_mismatched_installed_package_stops_before_instrumentation(self):
        code, report, seen, _ = self.exercise(changed=True)
        self.assertEqual((code, seen), (1, []))
        self.assertEqual(set(report["tests"].values()), {"NOT_RUN"})
