"""Temporary fake field records, without a phone or private participant inputs."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import field_collect as operator
from field_ledger import PIN, audit, digest, history, packed, receipt, write_once
from heldout_protocol import LABELS, load_protocol


class FieldJournalTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.slots,self.cfg,_=load_protocol(PIN)
        self.slots=self.slots["slots"]
        self.inv={}
        self.files={}
        for name,value in (("PRIVATE",self.root),("inventory",lambda:dict(self.inv)),
                           ("backup",self.backup)):
            mock=patch.object(operator,name,value)
            mock.start()
            self.addCleanup(mock.stop)

    def backup(self,before,after):
        for key in set(after)-set(before):
            area,fid=key.split("/")
            write_once(self.root/area/(fid+".json"),self.files[key])

    def session(self,i):
        receipt(self.root,"session",session=self.slots[i]["session_plan"],before=dict(self.inv),
                checks=dict(binding=self.cfg["binding"],consent=True,photo_c_distinct=True,policy_asset_absent=True))

    def start(self,i):
        if i%5==0:
            self.session(i)
        receipt(self.root,"armed",plan=self.slots[i],before=dict(self.inv))
        receipt(self.root,"started",slot=self.slots[i]["slot"])

    def save(self,i,sess,report="saved",stop="WINDOW_COMPLETE"):
        before=dict(self.inv)
        fid=str(uuid4())
        capture=dict(file_id=fid,attempt=str(uuid4()),session=sess,camera_session=sess,
                     label=LABELS[self.slots[i]["group"]],synthetic_only=False,
                     device=self.cfg["binding"]["device"],alignment=self.cfg["binding"]["alignment"],
                     capture_end_ms=15000 if stop=="WINDOW_COMPLETE" else 100,stop_reason=stop)
        for area,data in (("scores",capture),("maps",{"camera_session":sess})):
            key=area+"/"+fid
            self.files[key]=packed(data)
            self.inv[key]=digest(self.files[key])
        return operator.end_slot(self.slots[i],before,report,"temporary fixture")

    def test_files_cannot_be_reported_failed(self):
        self.start(0)
        with self.assertRaisesRegex(ValueError,"existing file"):
            self.save(0,str(uuid4()),"failed")
        self.assertEqual(len(list((self.root/"scores").glob("*.json"))),1)
        self.assertEqual(history(self.root)[0][-1]["event"],"export")
        with self.assertRaisesRegex(ValueError,"unresolved"):
            audit(self.root,self.inv)

    def test_cross_group_runtime_session_reuse(self):
        session=str(uuid4())
        self.start(0)
        self.save(0,session)
        for i in range(1,30):
            self.start(i)
            operator.end_slot(self.slots[i],dict(self.inv),"failed","simulated save error")
        self.start(30)
        with self.assertRaisesRegex(ValueError,"session reused"):
            self.save(30,session)

    def test_unknown_cancel_failed_early_stop_distinct(self):
        self.session(0)
        receipt(self.root,"armed",plan=self.slots[0],before={})
        operator.end_slot(self.slots[0],{},"start_unknown","no start witnessed")
        self.start(1)
        operator.end_slot(self.slots[1],{},"cancelled","operator cancelled")
        self.start(2)
        operator.end_slot(self.slots[2],{},"failed","save error")
        self.start(3)
        state=self.save(3,str(uuid4()),stop="PAGE_STOP")
        count=state["counts"]["known"]
        self.assertEqual([count[k] for k in ("planned","started","start_unknown","cancelled","failed",
                                              "recorded","early_or_other_stop","unexecuted")],[30,3,1,1,1,1,1,26])
        self.assertNotIn("no_decision",count)

    def test_unmatched_file_and_silent_replacement(self):
        self.start(0)
        self.save(0,str(uuid4()))
        with self.assertRaisesRegex(ValueError,"orphan"):
            audit(self.root,{})
        f=next((self.root/"scores").glob("*.json"))
        f.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"backup SHA"):
            audit(self.root,self.inv)

    def test_witness_cannot_remove_active_or_registered_slot(self):
        self.start(0)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            audit(self.root,self.inv)
        receipt(self.root,"armed",plan=self.slots[1],before={})
        with self.assertRaisesRegex(ValueError,"registration"):
            audit(self.root)

    def test_old_slot_cannot_be_retried_or_replaced(self):
        self.start(0)
        operator.end_slot(self.slots[0],{},"failed","witnessed")
        receipt(self.root,"armed",plan=self.slots[0],before={})
        with self.assertRaisesRegex(ValueError,"registration"):
            audit(self.root)

    def test_changed_reason_breaks_receipt(self):
        self.start(0)
        operator.end_slot(self.slots[0],{},"failed","original error")
        p=self.root/"journal/0004.json"
        p.write_bytes(p.read_bytes().replace(b"original error",b"revised reason"))
        with self.assertRaisesRegex(ValueError,"integrity"):
            history(self.root)

    def test_reason_only_and_unwitnessed_failure_rejected(self):
        self.session(0)
        receipt(self.root,"armed",plan=self.slots[0],before={})
        receipt(self.root,"observed_end",slot=self.slots[0]["slot"],report="failed",witness="reason")
        with self.assertRaisesRegex(ValueError,"unwitnessed start"):
            audit(self.root)

    def test_missing_pair_conflict(self):
        self.start(0)
        fid=str(uuid4())
        self.files["maps/"+fid]=b"{}"
        self.inv["maps/"+fid]=digest(b"{}")
        with self.assertRaisesRegex(ValueError,"unpaired"):
            operator.end_slot(self.slots[0],{},"saved","saved")

    def test_all_unexecuted_initially(self):
        s=audit(self.root,{})
        self.assertEqual([x["unexecuted"] for x in s["counts"].values()],[30]*3)
