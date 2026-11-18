import json
import unittest
from copy import deepcopy
from uuid import uuid4

import test_heldout_protocol as fixtures
from calibration import replay_pad
from field_ledger import PIN, digest, packed
from heldout_admission_v2 import EMPTY_EVENTS, admit
from heldout_protocol import encoded
from replay_identity_capture import capture_binding, replay
from replay_pilot import sequence


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        f = fixtures.HeldoutFreezeTest()
        f.setUp()
        e = f.record(30, [.9]*32)
        self.cfg = f.cfg
        self.plan = f.protocol["slots"][30]
        self.cap = json.loads(f.files[e["capture"]])
        self.mapping = json.loads(f.files[e["mapping"]])
        self.e = dict(e)
        self.truth = dict(slot=self.plan, protocol=PIN, template_version=8, template_id_sha256=None,
                          **{k:e[k] for k in ("camera_session","attempt","file_id")})
        self.cap["rows"].pop()
        for i,row in enumerate(self.cap["rows"], 1):
            row["frame_id"] = i
        for pos,kind in zip((6,11,17,24), sorted(EMPTY_EVENTS)):
            self.cap["rows"][pos].update(template_version=-1,target=-1,outcome=kind,candidates=0,
                                          pad=None,cosine=None,gap=None,top_candidate=None)

    def check(self,cap=None,**changes):
        raw = packed(self.cap if cap is None else cap)
        args = dict(expected_sha=digest(raw),closed=self.e,plan=self.plan,truth=self.truth,
                    mapping=self.mapping,synthetic=True)
        args.update(changes)
        return admit(raw,**args)

    def test_frozen_replay_identical_for_every_frame_and_presentation(self):
        original=packed(self.cap)
        admitted,counts=self.check()
        self.assertEqual(admitted,original)
        self.assertTrue(all(counts[k]==1 for k in EMPTY_EVENTS))
        def evaluate(raw):
            data=json.loads(raw)
            cfg=encoded(dict(schema=1,synthetic_only=True,binding=capture_binding(data),
                             candidate=dict(self.cfg["candidate"],margin=1.0),temporal=self.cfg["pad"]))
            truth=dict(camera_session=data["session"],attempt=data["attempt"],template_version=8,label="unknown",expected_template_id=None)
            metric=replay(raw,cfg,digest(cfg),self.mapping,truth,self.cfg["observation"],
                          assets_sha256=digest(encoded(data["assets"])),allow_synthetic=True)["metrics"]
            pad=replay_pad(sequence(data,allow_synthetic=True),self.cfg["pad"],.95,.20)
            return pad,metric
        before=evaluate(original)
        self.assertEqual(before,evaluate(admitted))
        self.assertTrue(before[0]["ever_live"] and before[1]["ever_wrong_accept"])
        self.assertEqual(len(before[0]["events"]),len(self.cap["rows"]))

    def test_nonresult_cannot_carry_any_score_alias_or_candidate(self):
        for k,v in (("pad",0.),("cosine",0.),("gap",0.),("top_candidate",str(uuid4())),("candidates",1)):
            with self.subTest(k=k):
                cap=deepcopy(self.cap);cap["rows"][6][k]=v
                with self.assertRaises(ValueError): self.check(cap)

    def test_source_and_illegal_sentinels(self):
        for k,v in (("target",3),("template_version",7),("epoch",-1),("epoch",99),
                    ("outcome","MODEL_RESULT"),("outcome","UNRECOGNIZED"),("outcome","MODEL_ERROR"),
                    ("config_version","0"*64),("frame_id",2),("time_ms",0)):
            with self.subTest(k=k,v=v):
                cap=deepcopy(self.cap);cap["rows"][6][k]=v
                with self.assertRaises(ValueError): self.check(cap)
        cap=deepcopy(self.cap);cap["session"]=str(uuid4())
        with self.assertRaises(ValueError): self.check(cap)
        with self.assertRaises(ValueError): self.check(expected_sha="0"*64)
        with self.assertRaises(ValueError): self.check(truth=dict(self.truth,template_version=7))
        with self.assertRaises(ValueError): self.check(mapping=dict(self.mapping,candidates={"bad":"other"}))

    def test_zero_candidate_model_remains_model(self):
        row=self.cap["rows"][0]
        row.update(candidates=0,cosine=None,top_candidate=None)
        self.assertEqual(self.check()[1]["MODEL_RESULT"],27)
        for key,value in (("template_version",-1),("template_version",9),("target",-1),("pad",None)):
            with self.subTest(key=key):
                cap=deepcopy(self.cap);cap["rows"][0][key]=value
                with self.assertRaises(ValueError): self.check(cap)

    def test_legitimate_target_and_epoch_transition_and_stale_v8(self):
        for r in self.cap["rows"][8:]:
            r["epoch"]=2
            if r["target"]>0: r["target"]=3
        self.cap["rows"][8].update(outcome="CANCELLED_STALE_RESULT",pad=None,cosine=None,gap=None,candidates=0,top_candidate=None)
        self.check()
        self.cap["rows"][10]["target"]=2
        with self.assertRaisesRegex(ValueError,"target rollback"): self.check()
