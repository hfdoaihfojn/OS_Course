import unittest
from audit_events import audit
class AuditTest(unittest.TestCase):
 def text(self,names):return '\n'.join(f'session=s frameId={0 if n in ("START","DESTROY") else 1} requestId={0 if n in ("START","DESTROY") else 1} event={n} ns={i}' for i,n in enumerate(names))
 def test_success(self):self.assertTrue(audit(self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','DESTROY']),True)['pass'])
 def test_duplicate_callback(self):self.assertFalse(audit(self.text(['CALLBACK','CALLBACK','DROPPED_BUSY_OR_INACTIVE']))['pass'])
 def test_illegal_transition(self):self.assertFalse(audit(self.text(['CALLBACK','RUN_START','APPLIED']))['pass'])
 def test_pair_without_start(self):self.assertFalse(audit(self.text(['CALLBACK','ORT_END','FAILED_RUN']))['pass'])
 def test_failure_records_aborted_run(self):r=audit(self.text(['CALLBACK','CONVERTED','SUBMITTED','RUN_START','ORT_START','FAILED_RUN']));self.assertTrue(r['pass']);self.assertEqual(2,len(r['aborted_stage_pairs']))
 def test_capture_boundary(self):r=audit(self.text(['CONVERTED','SUBMITTED','RUN_START']),True);self.assertFalse(r['pass']);self.assertTrue(r['partial_frames']);self.assertTrue(r['pending_at_capture'])
 def test_after_terminal(self):self.assertFalse(audit(self.text(['CALLBACK','DROPPED_BUSY_OR_INACTIVE','CONVERTED']))['pass'])
 def test_unpaired_success(self):self.assertFalse(audit(self.text(['CALLBACK','CONVERTED','SUBMITTED','RUN_START','ORT_START','RUN_END','APPLIED']))['pass'])
if __name__=='__main__':unittest.main()
