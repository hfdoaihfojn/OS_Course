import unittest
from anonymous_identity import top_correct
class AnonymousIdentityTest(unittest.TestCase):
 def fixture(self):
  row={'template_version':3,'cosine':.99,'top_candidate':'alias'}
  return ({'contract_revision':2,'camera_session':'s','attempt':'a','rows':[row]}, row, {'schema':'m4-candidate-map-v1','camera_session':'s','candidates':{'alias':'template-1'}}, {'camera_session':'s','attempt':'a','template_version':3,'label':'known','expected_template_id':'template-1'})
 def test_correct_wrong_unknown_and_no_result(self):
  c,r,m,t=self.fixture();self.assertTrue(top_correct(c,r,m,t));t['expected_template_id']='template-2';self.assertFalse(top_correct(c,r,m,t));t.update(label='unknown',expected_template_id=None);self.assertFalse(top_correct(c,r,m,t));r.update(cosine=None,top_candidate=None);self.assertIsNone(top_correct(c,r,m,t))
 def test_wrong_binding_or_missing_alias_fails(self):
  for field,value in [('camera_session','other'),('attempt','other'),('template_version',4)]:
   c,r,m,t=self.fixture();t[field]=value
   with self.assertRaises(ValueError):top_correct(c,r,m,t)
  c,r,m,t=self.fixture();m['camera_session']='other'
  with self.assertRaises(ValueError):top_correct(c,r,m,t)
  c,r,m,t=self.fixture();r['top_candidate']='missing'
  with self.assertRaises(ValueError):top_correct(c,r,m,t)

 def test_foreign_row_rejected(self):
  c,r,m,t=self.fixture()
  with self.assertRaises(ValueError):top_correct(c,dict(r,cosine=.8),m,t)
