import unittest
from copy import deepcopy
from uuid import uuid4
from heldout_batch_draft import check_planned_step, proposal, validate_draft
import test_heldout_admission_v2 as fixtures


class BatchDraftTest(unittest.TestCase):
    def setUp(self):
        self.draft=proposal()

    def test_all_original_session_assignments_and_partition(self):
        validate_draft(self.draft)
        blocks=self.draft["session_slots"]
        self.assertEqual([b[0]["group"] for b in blocks],["unknown"]*6+["screen"]*6)
        ids={s["slot"] for b in blocks for s in b}
        registered=set(self.draft["previous_registered"])
        pending=set(self.draft["known_not_scheduled"])
        self.assertEqual((len(ids),len(registered),len(pending),len(ids|registered|pending)),(60,9,21,90))

    def test_refuse_relabel_reorder_or_implied_release(self):
        for key,val in (("capture_authorized",True),("blocked_registered_slot",None),
                        ("unregistered_interrupted_slot","test-screen-01")):
            with self.subTest(key=key):
                d=dict(self.draft);d[key]=val
                with self.assertRaises(ValueError):validate_draft(d)
        d=deepcopy(self.draft)
        d["session_slots"][0][0]["attempt_plan"]=str(uuid4())
        with self.assertRaises(ValueError):validate_draft(d)
        d=deepcopy(self.draft);d["session_slots"].reverse()
        with self.assertRaises(ValueError):validate_draft(d)

    def test_60_new_pairs_and_no_claim_on_previous_pair(self):
        fid=str(uuid4()); inv={"scores/"+fid:"old score digest","maps/"+fid:"old map digest"}
        for i,plan in enumerate(s for block in self.draft["session_slots"] for s in block):
            new=str(uuid4()); after=dict(inv); after.update({"scores/"+new:"s","maps/"+new:"m"})
            self.assertEqual(check_planned_step(self.draft,i,plan,inv,after,"saved"),new)
            inv=after
        self.assertEqual(len(inv),122)
        plan=self.draft["session_slots"][0][0]
        with self.assertRaises(ValueError):check_planned_step(self.draft,0,plan,inv,inv,"saved")
        with self.assertRaises(ValueError):check_planned_step(self.draft,0,plan,inv,{},"failed")
        with self.assertRaises(ValueError):check_planned_step(self.draft,0,dict(plan,slot="test-known-10"),{},{},"failed")

    def test_unapproved_event_still_blocks(self):
        fixture=fixtures.AdmissionTest()
        fixture.setUp()
        fixture.cap["rows"][6]["outcome"]="CANCELLED_BEFORE_RUN"
        with self.assertRaisesRegex(ValueError,"unapproved sentinel"):
            fixture.check()
