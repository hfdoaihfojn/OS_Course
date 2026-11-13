import unittest,copy
from audit_dataset import audit
class DatasetTest(unittest.TestCase):
 def data(self):
  records=[]
  for i,(split,purpose,label,person) in enumerate([('enrollment','identity','enrolled','a'),('development','identity','enrolled','a'),('development','identity','unknown','b'),('development','pad','bona_fide','a'),('development','pad','attack','a')]):
   records.append(dict(id=str(i),participant=person,session='s'+str(i),attempt='a'+str(i),source_group='g'+str(i),split=split,purpose=purpose,label=label,medium='screen_static' if label=='attack' else 'live',consent_reference='synthetic-fixture-only',device='synthetic',date='2026-11-13',contract='fixture-v1'))
  return dict(schema=1,synthetic_only=True,model_lock_sha256='lock',records=records)
 def test_valid_metadata_not_calibration(self):
  r=audit(self.data(),'lock');self.assertTrue(r['structural_pass']);self.assertFalse(r['threshold_activation_allowed']);self.assertIn('test/pad/attack',r['missing_coverage'])
 def test_empty_is_not_evidence(self):
  d=self.data();d['records']=[];r=audit(d,'lock');self.assertEqual(r['records'],0);self.assertEqual(len(r['missing_coverage']),8);self.assertFalse(r['threshold_activation_allowed'])
 def test_split_leaks(self):
  for field in ['session','source_group','attempt']:
   d=self.data();d['records'][1][field]=d['records'][0][field];self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_duplicate(self):
  d=self.data();d['records'].append(copy.deepcopy(d['records'][0]));self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_missing_consent(self):
  d=self.data();d['records'][0]['consent_reference']='';self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_unknown_is_enrolled(self):
  d=self.data();d['records'][2]['participant']='a';self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_missing_enrollment(self):
  d=self.data();d['records'].pop(0);self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_lock_and_contract(self):
  self.assertFalse(audit(self.data(),'other')['structural_pass']);d=self.data();d['records'][1]['contract']='other';self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_attack_medium(self):
  d=self.data();d['records'][4]['medium']='live';self.assertFalse(audit(d,'lock')['structural_pass'])
 def test_no_result_retained(self):
  d=self.data();d['records'][1]['label']='no_face';r=audit(d,'lock');self.assertTrue(r['structural_pass']);self.assertEqual(r['counts']['development/identity/no_face'],1)
if __name__=='__main__':unittest.main()
