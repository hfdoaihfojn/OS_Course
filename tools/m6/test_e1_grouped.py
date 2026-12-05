import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from e1_field_records import grouped, POLICY


class GroupComparisonTest(unittest.TestCase):
    def put(self, root, version, reason, rows):
        identifier = str(uuid4())
        data = dict(schema="e1-field-v1", id=identifier, scene="UNKNOWN", template_version=version,
                    policy=POLICY, reason=reason, duration_ms=15000 if reason == "WINDOW_COMPLETE" else 100,
                    rows=rows)
        (root / (identifier + ".json")).write_text(json.dumps(data), encoding="utf-8")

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
