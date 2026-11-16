import unittest,copy
from presentation_ranking import rank
class PresentationRankingTest(unittest.TestCase):
 def report(self):
  return {'candidate':{'synthetic_id':1},'presentations':[{'attempt':g,'group':g,'pad_ever_live':g!='screen','metrics':{'ever_wrong_accept':False,'stable_correct':g=='known','truncated':False,'frame_counts':{'correct_accept':3} if g=='known' else {'rejected':3}}} for g in ('known','unknown','screen')]}
 def test_bad_first_frame_not_erased_by_recovery(self):
  a=self.report();a['presentations'][0]['metrics'].update(ever_wrong_accept=True,frame_counts={'wrong_accept':1,'correct_accept':3})
  result=rank([a],min_attempts_per_group=1);self.assertEqual(1,result['ranked'][0]['unsafe_attempts']);self.assertFalse(result['production_approved'])
 def test_screen_ever_live_counts_even_if_identity_rejected(self):
  a=self.report();a['presentations'][2]['pad_ever_live']=True
  self.assertEqual(1,rank([a],min_attempts_per_group=1)['ranked'][0]['unsafe_attempts'])
 def test_truncation_and_empty_remain_in_denominator(self):
  a=self.report();e=a['presentations'][0];e['pad_ever_live']=False;e['metrics'].update(stable_correct=False,truncated=True,frame_counts={})
  r=rank([a],min_attempts_per_group=1)['ranked'][0];self.assertEqual(1,r['truncated_attempts']);self.assertEqual(1,r['no_decision_attempts']);self.assertEqual(1,r['groups']['known'])
 def test_different_denominators_rejected(self):
  a=self.report();b=copy.deepcopy(a);b['candidate']['synthetic_id']=2;b['presentations'][0]['attempt']='replacement'
  with self.assertRaises(ValueError):rank([a,b],min_attempts_per_group=1)
 def test_missing_group_and_contradictory_flag_rejected(self):
  a=self.report();a['presentations'].pop()
  with self.assertRaises(ValueError):rank([a],min_attempts_per_group=1)
  a=self.report();a['presentations'][0]['metrics']['ever_wrong_accept']=True
  with self.assertRaises(ValueError):rank([a],min_attempts_per_group=1)
 def test_default_requires_ten_and_tie_is_deterministic(self):
  a=self.report()
  with self.assertRaises(ValueError):rank([a])
  b=copy.deepcopy(a);b['candidate']['synthetic_id']=2
  self.assertEqual(rank([a,b],min_attempts_per_group=1),rank([b,a],min_attempts_per_group=1))
