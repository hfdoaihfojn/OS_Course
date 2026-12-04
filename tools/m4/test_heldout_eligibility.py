import unittest
from copy import deepcopy

import test_heldout_model_error as fixtures
from calibration import replay_pad
from calibrate_sequences import encoded
from field_ledger import PIN, digest, packed
from heldout_eligibility import coverage, replay_input, source_gate, track
from heldout_protocol import LABELS
from identity_sequence import evaluate
from replay_identity_capture import capture_binding, replay
from replay_pilot import sequence


class GateTests(unittest.TestCase):
    def test_source_truth_cannot_resolve_conflict(self):
        slot = "test-screen-04"
        plan = dict(slot=slot, group="screen")
        closed = dict(slot=slot,status="recorded_source_conflict",evaluation_eligible=False,
                      actual_presentation="unconfirmed")
        row = source_gate(plan,LABELS["unknown"],closed)
        self.assertEqual((row["planned"],row["app_selected"],row["source_qualification"]),
                         ("screen","unknown","unconfirmed"))
        for group,label in (("unknown","unknown"),("screen","screen")):
            with self.assertRaises(ValueError):
                source_gate(dict(plan,group=group),LABELS[label],closed)

    def test_known_deviations_require_observation(self):
        for n in ("03","08"):
            plan = dict(slot="test-screen-"+n,group="screen")
            with self.assertRaises(ValueError):
                source_gate(plan,LABELS["screen"],dict(slot=plan["slot"],status="recorded"))

    def test_wrong_group_duplicate_and_quarantine(self):
        plan = dict(slot="test-screen-01",group="screen")
        with self.assertRaises(ValueError):
            source_gate(plan,LABELS["unknown"],dict(slot=plan["slot"],status="recorded"))
        r = dict(attempt="attempt",file_id="file")
        used=set()
        track(used,set(),r)
        for ids,blocked in ((used,set()),(set(),{"file"})):
            with self.assertRaises(ValueError):
                track(ids,blocked,r)

    def test_analysis_input_checks_frozen_slot_source_and_bytes(self):
        data=b"synthetic"
        row=dict(slot="test-screen-01",analysis="fixed_replay_candidate",status="recorded",
                 source_qualification="screen",planned="screen",app_selected="screen",
                 sha256=dict(scores=digest(data)))
        def manifest(rows): return packed(dict(protocol_sha256=PIN,primary=rows,supplement=[]))
        raw=manifest([row])
        self.assertEqual(replay_input(raw,digest(raw),row["slot"],data),"screen")
        for gate in ("source_unconfirmed","mixed_separate","pending_v4_approval","source_conflict","no_capture"):
            altered=manifest([dict(row,analysis=gate)])
            with self.assertRaises(ValueError):
                replay_input(altered,digest(altered),row["slot"],data)
        for raw,pin,source in ((raw,"0"*64,data),(raw,digest(raw),b"unassigned"),
                               (manifest([row,row]),digest(manifest([row,row])),data)):
            with self.assertRaises(ValueError):
                replay_input(raw,pin,row["slot"],source)

    def test_time_only_coverage_matches_frozen_math(self):
        rules=dict(window_ms=15000,max_gap_ms=1500,stable_frames=3,stable_ms=1000)
        for times,end,truncated in ((list(range(500,15001,1000)),15002,False),
                                    ([100],15001,True),([],15001,True),([100],100,True),
                                    ([100,14000,14999],15006,True)):
            rows=[dict(time_ms=t,state="insufficient",session="fixture",epoch=1,frame_id=i,target=1,
                       template_version=8,config_version="fixture") for i,t in enumerate(times)]
            self.assertEqual(coverage(times,end,rules),truncated)
            self.assertEqual(evaluate(rows,None,capture_end_ms=end,**rules)["truncated"],truncated)

    def test_synthetic_model_error_cannot_grant_live_or_identity(self):
        fixture=fixtures.ModelErrorTest()
        fixture.setUp()
        cap=deepcopy(fixture.f.cap)
        cap["rows"]=[cap["rows"][8]]
        raw,counts=fixture.check(cap)
        self.assertEqual((raw,counts["MODEL_ERROR"]),(packed(cap),1))
        cfg=fixture.f.cfg
        cfg_raw=encoded(dict(schema=1,synthetic_only=True,binding=capture_binding(cap),
                             candidate=dict(cfg["candidate"],margin=1.0),temporal=cfg["pad"]))
        truth=dict(camera_session=cap["session"],attempt=cap["attempt"],label="unknown",
                   template_version=8,expected_template_id=None)
        pad=replay_pad(sequence(cap,allow_synthetic=True),cfg["pad"],.95,.20)
        self.assertEqual((pad["events"],pad["ever_live"]),(["no_decision"],False))
        metrics=replay(raw,cfg_raw,digest(cfg_raw),fixture.f.mapping,truth,cfg["observation"],
                       assets_sha256=digest(encoded(cap["assets"])),allow_synthetic=True)["metrics"]
        self.assertEqual(metrics["frame_counts"],{"no_decision":1})
        self.assertEqual(metrics["detailed_frame_counts"],{"model_error":1})
        self.assertFalse(metrics["ever_wrong_accept"])
