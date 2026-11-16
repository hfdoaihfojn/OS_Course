import unittest
from export_private_scores import validate_capture
class PrivateExportTest(unittest.TestCase):
 def data(self):
  return dict(schema='m4-score-capture-v1',synthetic_only=False,participant='self',consent_reference='user-self-score-consent-20261114',attempt='00000000-0000-0000-0000-000000000001',session='00000000-0000-0000-0000-000000000001',device='synthetic',date='2026-11-14',alignment='fixture',assets={},stop_reason='USER_STOP',label='live-self-unassigned-split',rows=[dict(frame_id=1,time_ms=1,epoch=0,target=1,template_version=0,outcome='NO_FACE',pad=None,cosine=None,gap=None,candidates=0)])
 def test_versioned_time_contract(self):
  d=self.data();d.update(schema='m4-score-capture-v2',time_basis='policy-start-relative;model-error=error-observed-relative');validate_capture(d)
  d['time_basis']='guessed-start'
  with self.assertRaises(ValueError):validate_capture(d)
  del d['time_basis']
  with self.assertRaises(ValueError):validate_capture(d)
 def test_revision2_separates_ids_and_binds_alias(self):
  d=self.data();d.update(schema='m4-score-capture-v2',time_basis='policy-start-relative;model-error=error-observed-relative',contract_revision=2,file_id='00000000-0000-0000-0000-000000000002',camera_session='00000000-0000-0000-0000-000000000003',pad_history='reset-before-arm',denominator='admitted-frames;busy-callbacks-not-samples');d['session']=d['camera_session']
  d['rows'][0].update(config_version='unconfigured',top_candidate=None,outcome='CANCELLED_STALE_RESULT');validate_capture(d)
  d['session']=d['attempt']
  with self.assertRaises(ValueError):validate_capture(d)
 def test_window_complete_requires_elapsed_deadline(self):
  d=self.data();d.update(schema='m4-score-capture-v2',time_basis='policy-start-relative;model-error=error-observed-relative',contract_revision=2,file_id='00000000-0000-0000-0000-000000000002',camera_session=d['session'],pad_history='reset-before-arm',denominator='admitted-frames;busy-callbacks-not-samples',stop_reason='WINDOW_COMPLETE',capture_end_ms=15020,end_time_basis='capture-stop-relative')
  d['rows'][0].update(config_version='unconfigured',top_candidate=None)
  validate_capture(d)
  d['capture_end_ms']=14999
  with self.assertRaises(ValueError):validate_capture(d)
  d['capture_end_ms']=15020;d['stop_reason']='invented'
  with self.assertRaises(ValueError):validate_capture(d)
 def test_only_expected_fields(self):self.assertEqual(1,len(validate_capture(self.data())['rows']))
 def test_features_prohibited(self):
  d=self.data();d['rows'][0]['embedding']=[0]*512
  with self.assertRaises(ValueError):validate_capture(d)
 def test_authorized_purpose_pairs(self):
  for person,label,consent in [('participant-02','live-unknown-unassigned-split','participant-score-consent-20261114'),('self','screen-static-self-unassigned-split','user-screen-photo-consent-20261114')]:
   d=self.data();d.update(participant=person,label=label,consent_reference=consent);validate_capture(d)
   d['consent_reference']='user-self-score-consent-20261114'
   with self.assertRaises(ValueError):validate_capture(d)
 def test_other_participant_rejected(self):
  d=self.data();d['participant']='other'
  with self.assertRaises(ValueError):validate_capture(d)
 def test_duplicate_and_time_rejected(self):
  d=self.data();d['rows'].append(dict(d['rows'][0]))
  with self.assertRaises(ValueError):validate_capture(d)
  d=self.data();d['rows'][0]['time_ms']=-2
  with self.assertRaises(ValueError):validate_capture(d)
 def test_no_result_cannot_hide_score(self):
  d=self.data();d['rows'][0]['pad']=.5
  with self.assertRaises(ValueError):validate_capture(d)
 def test_gap_requires_second_candidate(self):
  d=self.data();d['rows'][0].update(outcome='MODEL_RESULT',pad=.5,cosine=.2,gap=.1,candidates=1)
  with self.assertRaises(ValueError):validate_capture(d)
 def test_nonfinite_rejected(self):
  d=self.data();d['rows'][0]['cosine']=float('nan')
  with self.assertRaises(ValueError):validate_capture(d)
if __name__=='__main__':unittest.main()
