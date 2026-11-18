import unittest
from unittest.mock import patch
from heldout_resume_v2 import page_for, validate_witness


class ResumeTest(unittest.TestCase):
    def test_new_session_must_differ_and_same_group_must_match(self):
        slots=[{"session_plan":"s1"},{"session_plan":"s2"},{"session_plan":"s2"}]
        old={"status":"recorded","camera_session":"one"}
        new={"status":"recorded","camera_session":"two"}
        with patch("heldout_resume_v2.live_page",return_value={"camera_session":"one"}):
            with self.assertRaisesRegex(ValueError,"isolation"): page_for(slots[1],[old],slots)
        with patch("heldout_resume_v2.live_page",return_value={"camera_session":"two"}):
            self.assertEqual(page_for(slots[1],[old],slots)["camera_session"],"two")
            page_for(slots[2],[old,new],slots)
        with patch("heldout_resume_v2.live_page",return_value={"camera_session":"three"}):
            with self.assertRaisesRegex(ValueError,"isolation"): page_for(slots[2],[old,new],slots)

    def test_after_save_must_match_registered_camera_frame_and_epoch(self):
        plan={"slot":"six"}
        witness=dict(plan=plan,camera_session="new",frame=20,epoch=2)
        closed={"camera_session":"new"}
        validate_witness(plan,witness,closed,[dict(frame_id=21,epoch=2)])
        for rec,rows in [(dict(camera_session="old"),[]),(closed,[dict(frame_id=20,epoch=2)]),
                         (closed,[dict(frame_id=25,epoch=1)])]:
            with self.assertRaises(ValueError): validate_witness(plan,witness,rec,rows)
