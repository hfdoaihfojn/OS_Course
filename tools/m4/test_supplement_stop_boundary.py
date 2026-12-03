import json
import unittest
from copy import deepcopy

import test_heldout_protocol as fixtures
from field_ledger import PIN, digest, packed
from heldout_protocol import encoded
from heldout_supplement_admission import SUPPLEMENT_SHA, approved
from replay_identity_capture import capture_binding, replay
from calibration import replay_pad
from replay_pilot import sequence
from supplement_stop_boundary import review


class BoundaryTest(unittest.TestCase):
    def setUp(self):
        f=fixtures.HeldoutFreezeTest()
        f.setUp()
        rec=f.record(0,[.9]*31,15008)
        self.plan=approved(SUPPLEMENT_SHA)["session_slots"][0][3]
        cap=json.loads(f.files[rec["capture"]])
        for row in cap["rows"]:
            row["frame_id"]+=1
        self.reference=deepcopy(cap)
        cap["rows"].append(dict(cap["rows"][-1],frame_id=32,time_ms=15002,target=-1,
                                template_version=-1,candidates=0,outcome="CANCELLED_AT_STOP",
                                pad=None,cosine=None,gap=None,top_candidate=None))
        self.cap=cap
        self.cfg=f.cfg
        self.mapping=json.loads(f.files[rec["mapping"]])
        self.truth=json.loads(f.files[rec["truth"]])
        common={k:rec[k] for k in ("attempt","camera_session","file_id")}
        self.args=dict(closed=dict(common,slot=self.plan["slot"],status="recorded"),plan=self.plan,
                       mapping=self.mapping,truth=dict(common,slot=self.plan,protocol=PIN,template_version=8,
                       template_id_sha256=digest(b"synthetic-enrolled")),
                       witness=dict(plan=self.plan,camera_session=cap["session"],epoch=1,frame=0),synthetic=True)

    def check(self,cap,**changes):
        raw=packed(cap)
        return review(raw,**dict(dict(self.args,expected_sha=digest(raw)),**changes))

    def test_complete_window_replay(self):
        view, audit=self.check(self.cap)
        self.assertEqual(view,packed(self.reference))
        self.assertEqual((audit["source_rows"],audit["window_rows"]),(32,31))
        self.assertNotEqual(audit["source_sha256"],audit["view_sha256"])
        cfg=encoded(dict(schema=1,synthetic_only=True,binding=capture_binding(self.cap),
                         candidate=dict(self.cfg["candidate"],margin=1.),temporal=self.cfg["pad"]))
        def metrics(raw):
            return replay(raw,cfg,digest(cfg),self.mapping,self.truth,self.cfg["observation"],
                          assets_sha256=digest(encoded(self.cap["assets"])),allow_synthetic=True)["metrics"]
        self.assertEqual(metrics(view),metrics(packed(self.reference)))
        self.assertEqual(replay_pad(sequence(json.loads(view),allow_synthetic=True),self.cfg["pad"],.95,.20),
                         replay_pad(sequence(self.reference,allow_synthetic=True),self.cfg["pad"],.95,.20))

    def test_short_observation_not_extended(self):
        cap=deepcopy(self.cap)
        cap["rows"]=cap["rows"][:2]+cap["rows"][-1:]
        view,_=self.check(cap)
        self.assertEqual(json.loads(view)["rows"][-1]["time_ms"],500)

    def test_bad_sentinels_and_boundaries(self):
        for key,value in (("time_ms",15000),("time_ms",15009),("frame_id",1),("epoch",0),
                          ("target",1),("template_version",8),("pad",0.),("cosine",0.),
                          ("gap",0.),("top_candidate","alias"),("candidates",1),
                          ("config_version","0"*64),("outcome","NO_FACE"),("outcome","MODEL_RESULT")):
            with self.subTest(key=key,value=value):
                cap=deepcopy(self.cap)
                cap["rows"][-1][key]=value
                with self.assertRaises(ValueError):self.check(cap)

    def test_scope_and_raw_integrity(self):
        with self.assertRaises(ValueError):self.check(self.cap,expected_sha="0"*64)
        with self.assertRaises(ValueError):self.check(self.cap,plan=dict(self.plan,slot="supp-known-35"))
        cap=deepcopy(self.cap);cap["stop_reason"]="PAGE_STOP"
        with self.assertRaises(ValueError):self.check(cap)
        cap=deepcopy(self.cap);cap["rows"][-2]["time_ms"]=15001
        with self.assertRaises(ValueError):self.check(cap)
