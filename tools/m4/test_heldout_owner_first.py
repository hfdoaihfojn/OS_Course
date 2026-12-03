"""No device: generated operator sessions and byte streams in a temporary directory."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import heldout_owner_first as field
import test_heldout_admission_v2 as v2
from field_ledger import PIN, packed, digest
from heldout_admission_v3 import admit
from heldout_owner_ledger import audit_segment


class SegmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.order=field.approved((field.EV/"order.sha256").read_text().split()[0])
        self.plans=self.order["session_slots"][0]
        self.base={}
        self.ids=set()
        for _ in range(10):
            fid=str(uuid4())
            for area in ("scores","maps"):
                self.base[area+"/"+fid]=digest((area+fid).encode())
            self.ids.update((fid,str(uuid4()),str(uuid4())))
        self.inv=self.base.copy()
        self.data={}
        self.camera=str(uuid4())
        self.saves=0
        self.fault=None
        self.parents=dict(order_sha256="fixture",protocol=PIN,old_head=field.HEAD,
                          old_inventory=field.HOLD,field_extension=field.verify_extension())
        fixture=v2.AdmissionTest()
        fixture.setUp()
        self.cap=fixture.cap
        self.cfg=fixture.cfg
        for name,value in dict(SEG=self.root,approved=lambda pin:self.order,
             historical=lambda:(self.base,self.ids,{}),checks=lambda:dict(binding=self.cfg["binding"],
             extension_sha256=self.parents["field_extension"],policy_asset_absent=True),
             inventory=lambda:dict(self.inv),adb=lambda *a:self.data[a[-1]],
             live_page=lambda:dict(camera_session=self.camera,frame=self.saves*100,epoch=1,ns=10,pid="1")).items():
            ctx=patch.object(field,name,value);ctx.start();self.addCleanup(ctx.stop)

    def user(self,prompt):
        if "现场同意" in prompt:return "Y" if self.saves==0 else ""
        if "保存成功" not in prompt:return ""
        fid=str(uuid4())
        cap=deepcopy(self.cap)
        att=next(iter(self.ids)) if self.fault=="old_id" else str(uuid4())
        cap.update(file_id=fid,attempt=att,camera_session=self.camera,session=self.camera,synthetic_only=False)
        cap["label"] = field.LABELS["unknown" if self.fault=="label" else "known"]
        cap.update(participant="self", consent_reference="user-self-score-consent-20261114")
        row=cap["rows"][0]
        row.update(frame_id=self.saves*100+1,time_ms=100,target=-1,template_version=-1,candidates=0,
                   pad=None,cosine=None,gap=None,top_candidate=None,outcome="CANCELLED_BEFORE_RUN")
        cap["rows"]=[row]
        for area,payload in (("scores",cap),("maps",dict(schema="m4-candidate-map-v1",camera_session=self.camera,candidates={}))):
            raw=packed(payload)
            self.inv[area+"/"+fid]=digest(raw)
            self.data[field.REMOTE[area]+"/"+fid+".json"]=raw
        self.saves+=1
        return ""

    def execute(self):
        with patch("builtins.input",side_effect=self.user),patch("builtins.print"):
            field.run("fixture")

    def test_five_manual_saves_and_session_seal(self):
        self.execute()
        state,_=field.verify_segment(self.order,self.parents,self.base,self.ids,self.inv)
        self.assertEqual(state["cursor"],5)
        self.assertEqual(state["counts"]["known"]["unexecuted"],15)
        self.assertEqual(self.plans[0]["slot"],"test-known-11")
        self.assertEqual(len(list((self.root/"session-seals").glob("*.json"))),1)
        # Restart with the next group but the old page; no additional slot can be armed.
        with patch("builtins.input",return_value="Y"),patch("builtins.print"):
            with self.assertRaisesRegex(ValueError,"session reuse"): field.run("fixture")

    def test_incomplete_or_changed_initial_inventory(self):
        for altered in ({},dict(self.base,**{next(iter(self.base)):"bad"})):
            self.inv=altered
            with self.assertRaises(ValueError): self.execute()
            self.assertFalse((self.root/"journal").exists())

    def test_wrong_label_preserved_and_restart_refused(self):
        self.fault="label"
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(len(list((self.root/"scores").glob("*.json"))),1)
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(self.saves,1)

    def test_prior_attempt_collision(self):
        self.fault="old_id"
        with self.assertRaises(ValueError): self.execute()
        with self.assertRaises(ValueError): self.execute()

    def test_wrong_group_or_parent(self):
        for group,parents in (("test-screen-session-01",self.parents),(self.plans[0]["session_plan"],{})):
            with tempfile.TemporaryDirectory() as t:
                path=Path(t)
                field.receipt(path,"session",session=group,before=self.base,parents=parents,
                    checks=dict(binding=self.cfg["binding"],extension_sha256=self.parents["field_extension"],
                                policy_asset_absent=True,consent=True,photo_c_distinct=True))
                with self.assertRaises(ValueError):
                    audit_segment(path,self.order,self.parents,self.base,self.ids,self.base)

    def test_four_sessions_stop_before_unknown(self):
        def operator(prompt):
            if "现场同意" in prompt:
                self.camera=str(uuid4())
                return "Y"
            return self.user(prompt)
        with patch("builtins.input",side_effect=operator),patch("builtins.print"):
            field.run("fixture")
        state,closed=field.verify_segment(self.order,self.parents,self.base,self.ids,self.inv)
        self.assertEqual([e["slot"] for e in closed],[f"test-known-{i:02d}" for i in range(11,31)])
        self.assertEqual(state["counts"]["unknown"]["started"],0)
        self.assertEqual(len(list((self.root/"session-seals").glob("*.json"))),4)
