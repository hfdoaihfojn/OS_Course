import unittest
from audit_events import audit
class AuditTest(unittest.TestCase):
 def text(self,names):return '\n'.join(f'session=s frameId={0 if n in ("START","STOP","DESTROY","INVALIDATED") else 1} requestId={0 if n in ("START","STOP","DESTROY","INVALIDATED") else 1} event={n} ns={i}' for i,n in enumerate(names))
 def test_success(self):self.assertTrue(audit(self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','STOP','DESTROY']),True)['pass'])
 def test_duplicate_callback(self):self.assertFalse(audit(self.text(['CALLBACK','CALLBACK','DROPPED_BUSY_OR_INACTIVE']))['pass'])
 def test_illegal_transition(self):self.assertFalse(audit(self.text(['CALLBACK','RUN_START','APPLIED']))['pass'])
 def test_pair_without_start(self):self.assertFalse(audit(self.text(['CALLBACK','ORT_END','FAILED_RUN']))['pass'])
 def test_failure_records_aborted_run(self):r=audit(self.text(['CALLBACK','CONVERTED','SUBMITTED','RUN_START','ORT_START','FAILED_RUN']));self.assertTrue(r['pass']);self.assertEqual(2,len(r['aborted_stage_pairs']))
 def test_capture_boundary(self):r=audit(self.text(['CONVERTED','SUBMITTED','RUN_START']),True);self.assertFalse(r['pass']);self.assertTrue(r['partial_frames']);self.assertTrue(r['pending_at_capture'])
 def test_after_terminal(self):self.assertFalse(audit(self.text(['CALLBACK','DROPPED_BUSY_OR_INACTIVE','CONVERTED']))['pass'])
 def test_unpaired_success(self):self.assertFalse(audit(self.text(['CALLBACK','CONVERTED','SUBMITTED','RUN_START','ORT_START','RUN_END','APPLIED']))['pass'])
 def test_destroy_cannot_restart_and_apply(self):self.assertFalse(audit(self.text(['DESTROY','START','STOP','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED']),True)['pass'])
 def test_old_frame_cannot_apply_after_restart(self):self.assertFalse(audit(self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','STOP','START','RUN_END','APPLIED','STOP','DESTROY']),True)['pass'])
 def test_inflight_cancel_after_stop_is_legal(self):self.assertTrue(audit(self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','STOP','RUN_END','CANCELLED_BEFORE_APPLY','DESTROY']),True)['pass'])
 def test_duplicate_start_and_stop(self):
  for names in [['START','START','STOP','DESTROY'],['START','STOP','STOP','DESTROY']]:self.assertFalse(audit(self.text(names),True)['pass'])
 def test_rotation_invalidates_frame(self):self.assertFalse(audit(self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','INVALIDATED','RUN_END','APPLIED','STOP','DESTROY']),True)['pass'])
 def test_explicit_generation_mismatch(self):
  text=self.text(['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','STOP','DESTROY'])
  text='\n'.join(line+(' generation=2' if 'event=APPLIED ' in line else ' generation=1') for line in text.splitlines())
  self.assertFalse(audit(text,True)['pass'])
 def test_new_callback_after_restart(self):self.assertTrue(audit(self.text(['START','STOP','START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','STOP','DESTROY']),True)['pass'])
 def test_closed_capture_cannot_begin_with_stop(self):self.assertFalse(audit(self.text(['STOP','START','STOP','DESTROY']),True)['pass'])
 def test_callback_before_first_start(self):
  for names in [['CALLBACK','DROPPED_BUSY_OR_INACTIVE','START','STOP','DESTROY'],['CALLBACK','START','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','STOP','DESTROY']]:
   for closed in (False,True):self.assertFalse(audit(self.text(names),closed)['pass'])
 def test_invalidated_after_destroy(self):self.assertFalse(audit(self.text(['START','STOP','DESTROY','INVALIDATED']),True)['pass'])
 def test_rotation_new_generation_continues(self):
  names=['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','INVALIDATED','RUN_END','CANCELLED_BEFORE_APPLY','CALLBACK','CONVERTED','SUBMITTED','RUN_START','RUN_END','APPLIED','STOP','DESTROY']
  lines=[];frame=0;gen=0
  for i,name in enumerate(names):
   if name=='CALLBACK':frame+=1
   if name in ('INVALIDATED','STOP','DESTROY'):gen+=1
   current=0 if name in ('START','STOP','DESTROY','INVALIDATED') else frame
   lines.append(f'session=s frameId={current} requestId={current} event={name} ns={i} generation={gen}')
  self.assertTrue(audit('\n'.join(lines),True)['pass'])
 def test_m4_stages_pair_and_order(self):
  names=['START','CALLBACK','CONVERTED','SUBMITTED','RUN_START','POSTPROCESS_END','M4_PAD_START','M4_PAD_END','M4_EMBED_START','M4_EMBED_END','RUN_END','APPLIED','STOP','DESTROY']
  self.assertTrue(audit(self.text(names),True)['pass'])
  self.assertFalse(audit(self.text([n for n in names if n!='M4_EMBED_END']),True)['pass'])
if __name__=='__main__':unittest.main()
