import unittest,copy
from analyze_pilot import summarize,describe
import test_private_export
class PilotTest(unittest.TestCase):
 def test_empty_scores_preserve_no_result(self):
  d=test_private_export.PrivateExportTest().data();r=summarize([d])['groups'][d['label']]
  self.assertEqual(1,r['captures']);self.assertEqual(1,r['rows']);self.assertIsNone(r['pad']);self.assertEqual({'NO_FACE':1},r['outcomes'])
 def test_frames_not_attempts(self):
  d=test_private_export.PrivateExportTest().data();d['rows'][0].update(outcome='MODEL_RESULT',pad=.3,cosine=.5,candidates=1)
  b=copy.deepcopy(d['rows'][0]);b.update(frame_id=2,time_ms=2,pad=.9);d['rows'].append(b)
  r=summarize([d]);g=r['groups'][d['label']];self.assertEqual(1,g['captures']);self.assertEqual(2,g['pad']['n']);self.assertAlmostEqual(.6,g['pad']['median']);self.assertFalse(r['threshold_selected'])
if __name__=='__main__':unittest.main()
