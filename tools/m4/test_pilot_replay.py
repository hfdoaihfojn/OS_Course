import unittest
from replay_pilot import longest_high
from calibration import replay_pad
class TemporalPilotTest(unittest.TestCase):
 def rows(self):return [dict(time_ms=i*100,session='s',target=1,frame_id=i,template_version=1,config_version='test',score=.999) for i in range(3)]
 def test_null_breaks_evidence(self):
  rows=self.rows();rows[1]['score']=None
  self.assertEqual(1,longest_high(rows,.9)['samples'])
  self.assertFalse(replay_pad(rows,dict(samples=2,max_gap_ms=1500,window_ms=3000),.9,.2)['ever_live'])
 def test_target_epoch_and_gap_break_runs(self):
  for field,value in [('target',2),('session','next'),('template_version',2),('time_ms',2000)]:
   rows=self.rows()[:2];rows[1][field]=value
   self.assertEqual(1,longest_high(rows,.9)['samples'])
 def test_contiguous_run(self):
  self.assertEqual({'samples':3,'span_ms':200},longest_high(self.rows(),.9))
if __name__=='__main__':unittest.main()
