import json
import unittest
from copy import deepcopy
from html.parser import HTMLParser
from io import BytesIO
from zipfile import ZipFile

from course_replay import EVIDENCE, PAGE, check_apk, field_outcomes, milestones, read, render


class ExhibitHtml(HTMLParser):
    def __init__(self):
        super().__init__()
        self.captions = 0
        self.external = []

    def handle_starttag(self, tag, attrs):
        if tag == "summary":
            self.captions += 1
        if tag in {"script", "iframe"} or any(k in {"src", "href"} for k, _ in attrs):
            self.external.append(tag)


class CourseReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = EVIDENCE / "e0-e6-fixed-v3/run-06"
        cls.witness = read(folder/"request-witness.json")
        cls.rows = [json.loads(line) for line in (folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]

    def test_page_regenerates_with_four_offline_experiments(self):
        page = PAGE.read_text(encoding="utf-8")
        self.assertEqual(page, render())
        parsed = ExhibitHtml()
        parsed.feed(page)
        self.assertEqual(parsed.captions, 4)
        self.assertEqual(parsed.external, [])

    def test_field_table_keeps_window_denominators_and_separate_arms(self):
        folder = EVIDENCE / "e1-field-k90"
        data = read(folder / "field-aggregates-3groups.json")
        audit = read(folder / "pad-audit-3groups.json")
        screen = next(g for g in data["groups"] if g["scene"] == "SCREEN")
        screen["on"]["attempt_outcomes"]["ever_attack"] = 1
        html = field_outcomes(data, audit)
        self.assertIn("曾判疑似攻击</td><td>2/3</td><td>1/3", html)
        self.assertIn("183 对帧", html)
        self.assertIn("1 次全窗未形成稳定判定", html)

    def test_timeline_uses_actual_callback_and_remote_event_clock(self):
        points = dict(milestones(self.witness, self.rows))
        self.assertEqual(points["分析回调"], 0)
        self.assertAlmostEqual(points["主线程应用结果"], 260.465834)
        self.assertAlmostEqual(points["服务发出结果"] - points["工作线程开始"], 190.723541)
        self.assertAlmostEqual(points["主进程收到结果"] - points["服务发出结果"], .114011)

    def test_duplicate_event_and_mixed_camera_epoch_are_rejected(self):
        ui = next(r for r in self.rows if r.get("request") == 71 and r.get("state") == "UI_APPLIED")
        with self.assertRaisesRegex(ValueError, "Repeated"):
            milestones(self.witness, self.rows+[ui])
        with self.assertRaisesRegex(ValueError, "another camera"):
            milestones(self.witness, [dict(r, epoch=17) if r is ui else r for r in self.rows])

    def test_scheduler_witness_must_match_the_application_request(self):
        witness = deepcopy(self.witness)
        witness["worker_ns"][0] += 1
        with self.assertRaisesRegex(ValueError, "disagree"):
            milestones(witness, self.rows)

    def test_stale_slot_and_unrelated_binder_receiver_are_rejected(self):
        for change in (dict(generation=3),dict(slot=2),dict(remote_tid=99)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Mismatched"):
                altered = [dict(r, **change) if r.get("state") == "REMOTE_ACCEPTED" and r.get("request") == 71 else r
                           for r in self.rows]
                milestones(self.witness, altered)

    def test_apk_check_rejects_missing_and_stale_pages(self):
        for name, content in (("assets/other.html", b"current"), ("assets/course/replay.html", b"old")):
            with self.subTest(name=name):
                apk = BytesIO()
                with ZipFile(apk, "w") as archive:
                    archive.writestr(name, content)
                with self.assertRaises(ValueError):
                    check_apk(apk, b"current")
