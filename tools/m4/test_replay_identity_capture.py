import unittest,json,hashlib
from pathlib import Path
from replay_identity_capture import replay
class ReplayIdentityTest(unittest.TestCase):
 def fixture(self):
  raw=(Path(__file__).resolve().parents[2]/'docs/evidence/m4/storage-device-20261116-190344/synthetic-capture.json').read_bytes();d=json.loads(raw)
  assets=hashlib.sha256(json.dumps(d['assets'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
  cfg=json.dumps(dict(synthetic_only=True,capture_assets_sha256=assets,alignment=d['alignment'],candidate=dict(identity_threshold=.7,margin=.1,live=.9,attack=.2),temporal=dict(samples=2,max_gap_ms=1000,window_ms=2000))).encode()
  mapping=dict(schema='m4-candidate-map-v1',camera_session=d['camera_session'],candidates={d['rows'][0]['top_candidate']:'synthetic-id'})
  truth=dict(camera_session=d['camera_session'],attempt=d['attempt'],template_version=8,label='known',expected_template_id='synthetic-id')
  return [raw,cfg,hashlib.sha256(cfg).hexdigest(),mapping,truth,dict(window_ms=1000,stable_frames=2,stable_ms=100,max_gap_ms=1000)],assets
 def test_bound_replay_and_unknown(self):
  args,assets=self.fixture();out=replay(*args,assets_sha256=assets,allow_synthetic=True);self.assertFalse(out['formal_evaluation']);self.assertEqual(1,out['metrics']['frame_counts']['correct_accept']);self.assertEqual(2,out['metrics']['frame_counts']['no_decision'])
  args[4].update(label='unknown',expected_template_id=None);self.assertTrue(replay(*args,assets_sha256=assets,allow_synthetic=True)['metrics']['ever_wrong_accept'])
 def test_digest_model_and_truth_mismatch(self):
  for mode in range(3):
   args,assets=self.fixture()
   if mode==0:args[2]='bad'
   elif mode==1:assets='bad'
   else:args[4]['attempt']='wrong'
   with self.assertRaises(ValueError):replay(*args,assets_sha256=assets,allow_synthetic=True)

 def test_empty_library_and_ambiguity_keep_android_classification(self):
  for mode,expected in [('empty','unknown'),('gap','uncertain'),('low','unknown')]:
   args,assets=self.fixture();capture=json.loads(args[0])
   for row in capture['rows'][:2]:
    if mode=='empty':row.update(cosine=None,top_candidate=None,candidates=0,gap=None)
    elif mode=='gap':row.update(candidates=2,gap=.01)
    else:row.update(cosine=.1)
   args[0]=json.dumps(capture).encode()
   report=replay(*args,assets_sha256=assets,allow_synthetic=True)
   self.assertEqual(1,report['metrics']['detailed_frame_counts'][expected])
