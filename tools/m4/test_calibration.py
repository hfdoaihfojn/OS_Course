import unittest,copy
from calibration import select,validate,evaluate,heldout,group_hashes,statistics,replay_pad
class CalibrationTest(unittest.TestCase):
 def test_epoch_resets_history_without_changing_camera_session(self):
  frames=[dict(session='camera',epoch=i,target=1,frame_id=0,time_ms=100*i,score=.99) for i in (1,2)]
  t=dict(samples=2,max_gap_ms=1000,window_ms=2000)
  self.assertFalse(replay_pad(frames,t,.9,.2)['ever_live'])
  frames.append(dict(session='camera',epoch=2,target=1,frame_id=1,time_ms=300,score=.99))
  self.assertTrue(replay_pad(frames,t,.9,.2)['ever_live'])
 def test_android_stream_gap_cap(self):
  seq=[dict(time_ms=t,session='s',epoch=1,target=1,template_version=1,config_version='c',frame_id=i,score=.99) for i,t in enumerate((0,2000))]
  self.assertFalse(replay_pad(seq,dict(samples=2,max_gap_ms=3000,window_ms=6000),.9,.2)['ever_live'])
 def data(self):
  rows=[]
  for i,(kind,label,score) in enumerate([('identity','known',.9),('identity','unknown',.2),('pad','live',.9),('pad','attack',.1)]):
   rows.append(dict(id=str(i),split='calibration',consent_reference='synthetic',participant='fixture',session='s'+str(i),attempt='a'+str(i),source_group='g'+str(i),kind=kind,label=label,score=score,gap=.3,enrollment_session='register',top_correct=label=='known'))
  return rows
 def config(self):return dict(identity_threshold=.8,margin=.1,live=.8,attack=.2)
 def test_single_candidate_matches_runtime_without_invented_gap(self):
  d=self.data();d[0]['gap']=None;d[0]['candidates']=1;validate(d)
  self.assertEqual(1,evaluate(d,**self.config())['identity/known/correct'])
  d[0]['candidates']=2
  with self.assertRaises(AssertionError):validate(d)
 def test_attack_sequence_overrides_null_summary_and_counts_no_results(self):
  d=self.data();r=d[-1];r['score']=None;r['sequence']=[dict(time_ms=i*100,session='s',target=1,frame_id=i,score=.99) for i in range(2)]
  t=dict(samples=2,max_gap_ms=1000,window_ms=2000)
  rows=[r];counts=evaluate(rows,**self.config(),temporal=t);self.assertEqual(1,counts['pad/attack/live'])
  for seq in ([],[dict(time_ms=0,session='s',target=1,frame_id=0,score=None)]):
   missing=copy.deepcopy(r);missing['id']='missing';missing['sequence']=seq
   stats=statistics([r,missing],self.config(),t)
   self.assertEqual(2,stats['metrics']['pad/attack']['attempts']);self.assertEqual(1,stats['counts']['pad/attack/no_decision'])
  del r['sequence']
  with self.assertRaises(AssertionError):evaluate([r],**self.config(),temporal=t)
 def test_selection(self):self.assertEqual(self.config(),select(self.data(),[self.config()],1)['candidate'])
 def test_insufficient(self):
  with self.assertRaises(AssertionError):select(self.data(),[self.config()],2)
 def test_leakage(self):
  d=self.data();r=copy.deepcopy(d[0]);r.update(id='test',split='test',attempt='other');d.append(r)
  with self.assertRaises(AssertionError):validate(d)
 def test_final_test_not_used_for_selection(self):
  d=self.data();r=copy.deepcopy(d[1]);r.update(id='heldout',split='test',attempt='heldout',session='heldout',source_group='heldout',score=1.0);d.append(r)
  self.assertEqual(select(self.data(),[self.config()],1),select(d,[self.config()],1))
 def test_no_decision_retained(self):
  d=self.data();d[0]['score']=None;self.assertEqual(1,evaluate(d,**self.config())['identity/known/no_decision'])
 def test_nonfinite_and_duplicate_attempt(self):
  d=self.data();d[0]['score']=float('nan')
  with self.assertRaises(AssertionError):validate(d)
  d=self.data();r=copy.deepcopy(d[0]);r['id']='copy';d.append(r)
  with self.assertRaises(AssertionError):validate(d)
 def test_heldout_overlap_rejected(self):
  d=self.data();f={'candidate':self.config(),'selection_groups':group_hashes(d)}
  for r in d:r['split']='test'
  with self.assertRaises(AssertionError):heldout(d,f)
 def test_statistics_include_unknown_and_missing(self):
  d=self.data();d[0]['score']=None;r=statistics(d,self.config())
  self.assertEqual(1,r['metrics']['identity/known']['attempts']);self.assertEqual(1.0,r['metrics']['identity/known']['fractions']['no_decision'])
 def test_temporal_pad_resets_on_target_gap_and_attack(self):
  t=dict(samples=2,max_gap_ms=100,window_ms=200)
  seq=[dict(time_ms=i*50,session='s',target='a',frame_id=i,score=x) for i,x in enumerate([.9,.9,.1,.1])]
  self.assertEqual(['no_decision','live','no_decision','attack'],replay_pad(seq,t,.8,.2)['events'])
  seq[1]['target']='b';self.assertEqual('no_decision',replay_pad(seq[:2],t,.8,.2)['final'])
  seq[1]['target']='a';seq[1]['time_ms']=150;self.assertEqual('no_decision',replay_pad(seq[:2],t,.8,.2)['final'])
 def test_repeated_supporting_frame_rejected(self):
  t=dict(samples=2,max_gap_ms=100,window_ms=200)
  seq=[dict(time_ms=i*50,session='s',target='a',frame_id=1,score=.9) for i in range(2)]
  with self.assertRaises(AssertionError):replay_pad(seq,t,.8,.2)
 def test_template_version_resets_pad(self):
  t=dict(samples=2,max_gap_ms=100,window_ms=200)
  seq=[dict(time_ms=i*50,session='s',target='a',frame_id=i,template_version=i,score=.9) for i in range(2)]
  self.assertEqual('no_decision',replay_pad(seq,t,.8,.2)['final'])
if __name__=='__main__':unittest.main()
