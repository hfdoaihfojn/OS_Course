import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from e1_field_records import field_report, grouped, pad_audit, pad_window_support, POLICY


class GroupComparisonTest(unittest.TestCase):
    def test_equal_totals_can_hide_opposite_changes_in_two_paired_attempts(self):
        match = dict(state="MATCH", faces=1, pad=1.0, cosine=0.8)
        unknown = dict(match, state="UNKNOWN", cosine=0.1)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for a, b in ((match, unknown), (unknown, match), (unknown, unknown)):
                self.put(root, 1, "WINDOW_COMPLETE", [dict(frame=1, elapsed_ms=10, off=a, on=b)])
            self.put(root, 1, "MANUAL_STOP", [dict(frame=1, elapsed_ms=10, off=match, on=match)])
            data = grouped(root)
            group = data["groups"][0]
            self.assertEqual(group["paired_attempts"]["ever_matched"],
                             dict(both=0, off_only=1, on_only=1, neither=1))
            for arm in ("off", "on"):
                self.assertEqual(group[arm]["attempt_outcomes"]["ever_matched"], 1)
            self.assertIn("| 未注册真人 | 曾误接身份 | 0 | 1 | 1 | 1 |", field_report(data))

    def test_boolean_is_not_an_integer_frame_number(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.put(root, 1, "WINDOW_COMPLETE", [dict(frame=True, elapsed_ms=1, error="INPUT_ERROR")])
            with self.assertRaisesRegex(ValueError, "frame timing"):
                grouped(root)

    def test_pad_requires_three_consecutive_scores_in_the_right_band(self):
        def replay(times, scores, decision):
            rows = [dict(elapsed_ms=t, on=dict(state="INSUFFICIENT", pad=s)) for t, s in zip(times, scores)]
            rows[-1]["on"]["state"] = decision
            return pad_window_support(rows, "on")
        self.assertEqual(replay([0, 1500, 3000], [.95]*3, "MATCH")["unsupported"], 0)
        self.assertEqual(replay([0, 1500, 3000], [.20]*3, "ATTACK_SUSPECTED")["eligible_attack"], 1)
        for times, scores, decision in [
                ([0, 1501, 3000], [.95]*3, "UNKNOWN"),
                ([0, 1500, 1500], [.20]*3, "ATTACK_SUSPECTED"),
                ([0, 100, 200], [.95, None, .95], "MATCH"),
                ([0, 100, 200], [.20, .21, .20], "ATTACK_SUSPECTED"),
                ([0, 100, 200], [.20]*3, "MATCH")]:
            with self.subTest(times=times, scores=scores, decision=decision):
                self.assertEqual(replay(times, scores, decision)["unsupported"], 1)
        # Receipts omit tracking resets. Eligibility alone cannot require a stable verdict.
        self.assertEqual(replay([0, 10, 20], [.95]*3, "INSUFFICIENT")["unsupported"], 0)

    def test_pad_audit_isolates_arms_and_never_joins_attempts(self):
        good = dict(state="INSUFFICIENT", faces=1, pad=.1, cosine=.8)
        attack = dict(good, state="ATTACK_SUSPECTED")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.put(root, 1, "WINDOW_COMPLETE", [dict(frame=i, elapsed_ms=i, off=good, on=good) for i in (1, 2)])
            self.put(root, 1, "WINDOW_COMPLETE", [dict(frame=1, elapsed_ms=3, off=attack, on=good)])
            self.put(root, 1, "MANUAL_STOP", [dict(frame=1, elapsed_ms=5, off=attack, on=attack)])
            off, on = pad_audit(root)
            self.assertEqual((off["windows"], off["unsupported"], off["undecided_windows"]), (2, 1, 1))
            self.assertEqual((on["windows"], on["unsupported"], on["undecided_attack_frames"]), (2, 0, 3))

    def put(self, root, version, reason, rows, scene="UNKNOWN"):
        identifier = str(uuid4())
        data = dict(schema="e1-field-v1", id=identifier, scene=scene, template_version=version,
                    policy=POLICY, reason=reason, duration_ms=15000 if reason == "WINDOW_COMPLETE" else 100,
                    rows=rows)
        (root / (identifier + ".json")).write_text(json.dumps(data), encoding="utf-8")
        return identifier

    def test_interrupted_match_never_counts_as_full_attempt(self):
        match = dict(state="MATCH", faces=1, pad=1.0, cosine=0.8)
        unknown = dict(state="UNKNOWN", faces=1, pad=1.0, cosine=0.1)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.put(root, 1, "MANUAL_STOP", [dict(frame=1, elapsed_ms=10, off=match, on=match)])
            self.put(root, 1, "WINDOW_COMPLETE", [dict(frame=1, elapsed_ms=10, off=unknown, on=unknown)])
            self.put(root, 2, "NO_FRAMES", [])
            a, b = grouped(root)["groups"]
            self.assertEqual(a["local_stop_reasons"], {"MANUAL_STOP": 1, "WINDOW_COMPLETE": 1})
            self.assertEqual(a["off"]["attempt_outcomes"]["ever_unknown"], 1)
            self.assertEqual(a["on"]["attempt_outcomes"]["ever_matched"], 0)
            self.assertEqual((b["template_version"], b["complete_attempts"]), (2, 0))
            self.assertIsNone(b["pad"]["max_abs_difference"])

    def test_one_sided_score_and_invalid_frame_are_visible(self):
        face = dict(state="MATCH", faces=1, pad=0.99, cosine=0.9)
        empty = dict(state="NO_FACE", faces=0, pad=None, cosine=None)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.put(root, 1, "WINDOW_COMPLETE", [
                dict(frame=1, elapsed_ms=10, off=empty, on=face),
                dict(frame=2, elapsed_ms=20, error="PAIR_INVALID")])
            result = grouped(root)
            group = result["groups"][0]
            self.assertEqual(set(result["missing_scenes"]), {"SELF", "SCREEN"})
            self.assertEqual((group["frames"], group["row_errors"], group["state_disagreements"],
                              group["face_count_disagreements"]), (2, 1, 1, 1))
            self.assertEqual(group["pad"]["one_available"], 1)
            self.assertEqual(group["cosine"]["both_available"], 0)
            self.assertIsNone(group["cosine"]["max_abs_difference"])

    def test_interrupted_and_cross_revision_windows_do_not_complete_a_batch(self):
        face = dict(state="UNKNOWN", faces=1, pad=1.0, cosine=0.1)
        rows = [dict(frame=1, elapsed_ms=8, off=face, on=face)]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIn("尚无已导出的窗口", field_report(grouped(root)))
            for scene in ("SELF", "SCREEN"):
                for _ in range(3):
                    self.put(root, 1, "WINDOW_COMPLETE", rows, scene)
            for _ in range(3):
                self.put(root, 2, "WINDOW_COMPLETE", rows)
            token = self.put(root, 1, "MANUAL_STOP", rows)
            partial = field_report(grouped(root))
            self.assertNotIn(token, partial)
            self.assertNotIn("三场景均已取得", partial)
            self.assertIn("| 未注册真人 | 0／1 | —", partial)
            for _ in range(3):
                self.put(root, 1, "WINDOW_COMPLETE", rows)
            self.assertEqual(field_report(grouped(root)).count("三场景均已取得"), 1)

    def test_mixed_live_attack_and_error_counts_are_preserved(self):
        good = dict(state="MATCH", faces=1, pad=0.99681, cosine=0.74123)
        attack = dict(state="ATTACK_SUSPECTED", faces=1, pad=0.1, cosine=0.2)
        error = dict(state="MODEL_ERROR", faces=None, pad=None, cosine=None, error="TestFault")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            token = self.put(root, 1, "WINDOW_COMPLETE", [
                dict(frame=1, elapsed_ms=1, off=good, on=error),
                dict(frame=2, elapsed_ms=2, off=attack, on=attack)], "SCREEN")
            data = grouped(root)
            self.assertEqual(data["groups"][0]["known_face_counts"], dict(pairs=1, different=0, unavailable=1))
            report = field_report(data)
            self.assertIn("| 屏幕照片 | 关 | 1/1 | 0/1 | 0/1 | 1/1 | 1/1 | 1/1 | 0/1 | 0 |", report)
            self.assertIn("| 屏幕照片 | 开 | 0/1 | 1/1 | 0/1 | 0/1 | 1/1 | 0/1 | 0/1 | 1 |", report)
            for private_value in (token, "0.99681", "0.74123", "TestFault"):
                self.assertNotIn(private_value, report)
