"""Synthetic evidence only. The field collector continues to use the pinned v3."""
import unittest
from copy import deepcopy

import heldout_admission_v3 as frozen
import heldout_admission_v4_candidate as candidate
import test_heldout_segment as fixtures
from field_ledger import digest, packed


class ModelErrorTest(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.CancelBeforeRunTests()
        self.f.setUp()
        self.f.cap["rows"][8].update(self.f.cap["rows"][6], frame_id=self.f.cap["rows"][8]["frame_id"], time_ms=self.f.cap["rows"][8]["time_ms"], outcome="MODEL_ERROR")

    def check(self, cap, adapter=candidate):
        f = self.f
        raw = packed(cap)
        return adapter.admit(raw,expected_sha=digest(raw),closed=f.e,plan=f.plan,
                             truth=f.truth,mapping=f.mapping,witness=f.w,synthetic=True)

    def test_frozen_rejects_and_candidate_preserves_error(self):
        with self.assertRaises(frozen.RowConflict):
            self.check(self.f.cap,frozen)
        raw, counts = self.check(self.f.cap)
        self.assertEqual(raw, packed(self.f.cap))
        self.assertEqual(counts["MODEL_ERROR"], 1)
        self.assertEqual(sum(counts.values()),len(self.f.cap["rows"]))

    def test_invalid_rows(self):
        for key,value in (("target",1),("template_version",8),("candidates",1),("pad",0.),
                          ("cosine",0.),("gap",0.),("top_candidate","fake"),("config_version","fake"),
                          ("epoch",0),("frame_id",1),("time_ms",0),("outcome","INPUT_ERROR"),
                          ("outcome","MODEL_RESULT")):
            with self.subTest(key=key):
                cap=deepcopy(self.f.cap)
                cap["rows"][8][key]=value
                with self.assertRaises(ValueError): self.check(cap)

    def test_synthetic_replay_equivalence(self):
        # The frozen test compares all PAD events and complete presentation metrics.
        self.f.check=lambda: self.check(self.f.cap)
        self.f.test_frozen_replay_identical_for_every_frame_and_presentation()
