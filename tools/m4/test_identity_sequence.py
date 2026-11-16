import unittest
from identity_sequence import evaluate
class IdentitySequenceTest(unittest.TestCase):
 def row(self,t,identity='self',**extra):
  return dict(time_ms=t,state='accepted',session='s',epoch=1,frame_id=t,target=1,template_version=1,config_version='synthetic-config',accepted_identity=identity,calibrated=True,pad_valid=True,**extra)
 def runseq(self,rows,truth='self'):return evaluate(rows,truth,window_ms=1000,stable_frames=2,stable_ms=100,max_gap_ms=250)
 def test_wrong_not_erased_by_stable_correct(self):
  r=self.runseq([self.row(0,'other'),self.row(100),self.row(200)])
  self.assertTrue(r['ever_wrong_accept']);self.assertTrue(r['stable_correct']);self.assertEqual(200,r['time_to_stable_correct_ms']);self.assertEqual('wrong_accept',r['first_decision']['outcome'])
 def test_unknown_and_no_decision(self):
  self.assertTrue(self.runseq([self.row(0)],None)['ever_wrong_accept'])
  f=self.row(0);f.update(state='no_decision',accepted_identity=None)
  r=self.runseq([f]);self.assertFalse(r['ever_wrong_accept']);self.assertFalse(r['stable_correct']);self.assertIsNone(r['first_decision'])
 def test_generation_and_invalid_decision(self):
  a=self.row(0);b=self.row(100);b['epoch']=2;self.assertFalse(self.runseq([a,b])['stable_correct'])
  for key,value in [('calibrated',False),('pad_valid',False),('config_version','unconfigured')]:
   bad=self.row(0);bad[key]=value
   with self.assertRaises(ValueError):self.runseq([bad])
 def test_gap_breaks_stability(self):
  self.assertFalse(self.runseq([self.row(0),self.row(500)])["stable_correct"])
 def test_outside_window_or_duplicate_rejected(self):
  for rows in ([self.row(1001)],[self.row(0),self.row(0)]):
   with self.assertRaises(ValueError):self.runseq(rows)

 def test_short_capture_cannot_claim_complete_window(self):
  r=evaluate([self.row(0),self.row(100)],'self',window_ms=10000,stable_frames=2,stable_ms=100,max_gap_ms=250)
  self.assertTrue(r['stable_correct']);self.assertFalse(r['window_complete']);self.assertTrue(r['truncated']);self.assertFalse(r['stable_correct_entire_window'])
 def test_unknown_rejection_has_own_metric(self):
  rows=[self.row(0),self.row(100)]
  for r in rows:r.update(state='unknown',accepted_identity=None)
  result=self.runseq(rows,None);self.assertTrue(result['stable_unknown_rejection']);self.assertFalse(result['stable_correct'])

 def test_stop_time_independent_of_last_frame(self):
  rows=[self.row(t) for t in (0,5000,9500)]
  r=evaluate(rows,'self',window_ms=10000,stable_frames=2,stable_ms=100,max_gap_ms=6000,capture_end_ms=10020,stop_reason='USER_STOP')
  self.assertTrue(r['window_complete']);self.assertEqual(500,r['unobserved_tail_ms']);self.assertFalse(r['continuous_correctness_proven'])
  r=evaluate(rows,'self',window_ms=10000,stable_frames=2,stable_ms=100,max_gap_ms=6000,capture_end_ms=9500,stop_reason='PAGE_STOP')
  self.assertTrue(r['truncated']);self.assertIn('early_capture_end',r['coverage_failures'])
 def test_no_end_time_does_not_infer_completion(self):
  r=evaluate([self.row(0),self.row(100)],'self',window_ms=100,stable_frames=2,stable_ms=100,max_gap_ms=100)
  self.assertFalse(r['window_complete']);self.assertIn('stop_time_unrecorded',r['coverage_failures'])

 def test_approved_fifteen_second_plan(self):
  import json
  from pathlib import Path
  plan=json.loads((Path(__file__).resolve().parents[2]/'docs/models/m4-collection-plan.json').read_text(encoding='utf-8'))
  rules=plan['rules']
  rows=[self.row(t) for t in range(0,15001,500)]
  result=evaluate(rows,'self',capture_end_ms=15020,stop_reason='WINDOW_COMPLETE',**rules)
  self.assertTrue(result['window_complete']);self.assertEqual(1000,result['time_to_stable_correct_ms'])
  self.assertFalse(result['continuous_correctness_proven'])
  rows[0]['accepted_identity']='other'
  self.assertTrue(evaluate(rows,'self',capture_end_ms=15020,**rules)['ever_wrong_accept'])
  early=evaluate(rows[:3],'self',capture_end_ms=1000,stop_reason='PAGE_STOP',**rules)
  self.assertTrue(early['truncated']);self.assertTrue(early['ever_wrong_accept'])
  with self.assertRaises(ValueError):evaluate(rows+[self.row(15001)],'self',capture_end_ms=15020,**rules)
