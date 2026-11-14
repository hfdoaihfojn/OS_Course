import unittest
from export_private_scores import validate_capture
class PrivateExportTest(unittest.TestCase):
 def data(self):
  return dict(schema='m4-score-capture-v1',synthetic_only=False,participant='self',consent_reference='user-self-score-consent-20261114',attempt='fixture',session='fixture',device='synthetic',date='2026-11-14',alignment='fixture',assets={},stop_reason='USER_STOP',label='live-self-unassigned-split',rows=[dict(frame_id=1,time_ms=1,epoch=0,target=1,template_version=0,outcome='NO_FACE',pad=None,cosine=None,gap=None,candidates=0)])
 def test_only_expected_fields(self):self.assertEqual(1,len(validate_capture(self.data())['rows']))
 def test_features_prohibited(self):
  d=self.data();d['rows'][0]['embedding']=[0]*512
  with self.assertRaises(ValueError):validate_capture(d)
 def test_other_participant_rejected(self):
  d=self.data();d['participant']='other'
  with self.assertRaises(ValueError):validate_capture(d)
 def test_nonfinite_rejected(self):
  d=self.data();d['rows'][0]['cosine']=float('nan')
  with self.assertRaises(ValueError):validate_capture(d)
if __name__=='__main__':unittest.main()
