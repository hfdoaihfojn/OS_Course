import copy,unittest
from score_binding import bind
import test_dataset
class BindingTest(unittest.TestCase):
 def fixture(self):
  m=test_dataset.DatasetTest().data();m['schema']=2
  for r in m['records']:
   if r['split']=='development':r['split']='calibration'
  labels={'enrolled':'known','unknown':'unknown','bona_fide':'live','attack':'attack'}
  rows=[]
  for r in m['records'][1:]:
   q={k:r[k] for k in ('id','participant','session','attempt','source_group','split','consent_reference')}
   q.update(kind=r['purpose'],label=labels[r['label']],score=.4,gap=.2,top_correct=r['label']=='enrolled',enrollment_session='s0')
   rows.append(q)
  return m,dict(synthetic_only=True,records=rows)
 def test_valid(self):
  m,s=self.fixture();self.assertTrue(bind(m,s,'lock')['structural_pass'])
 def test_missing_attempt(self):
  m,s=self.fixture();s['records'].pop()
  with self.assertRaises(ValueError):bind(m,s,'lock')
 def test_metadata_and_label_tampering(self):
  for key,value in [('consent_reference','other'),('label','unknown'),('enrollment_session','other')]:
   m,s=self.fixture();s['records'][0][key]=value
   with self.assertRaises(ValueError):bind(m,s,'lock')
 def test_synthetic_cannot_be_real(self):
  m,s=self.fixture();s['synthetic_only']=False
  with self.assertRaises(ValueError):bind(m,s,'lock')
 def test_no_result_retained(self):
  m,s=self.fixture();m['records'][1]['label']='no_face';s['records'][0]['score']=None
  with self.assertRaises(ValueError):bind(m,s,'lock')
  s['records'][0]['ground_truth_reference']='synthetic-observer';self.assertTrue(bind(m,s,'lock')['structural_pass'])
 def test_pad_frame_session(self):
  m,s=self.fixture();s['records'][2]['sequence']=[dict(session='wrong')]
  with self.assertRaises(ValueError):bind(m,s,'lock')
if __name__=='__main__':unittest.main()
