import unittest,json,tempfile,subprocess,sys,copy
from pathlib import Path
from evaluate_identity_bundle import sha,evaluate_bundle
from replay_identity_capture import capture_binding
from calibration import group_hashes
ROOT=Path(__file__).resolve().parents[2]
class IdentityBundleTest(unittest.TestCase):
 def setup_files(self,d):
  raw=(ROOT/'docs/evidence/m4/storage-device-20261116-190344/synthetic-capture.json').read_bytes();c=json.loads(raw)
  source=json.loads((ROOT/'docs/evidence/m4/core-closeout-20261114/synthetic-temporal-scores.json').read_text());source['binding']=capture_binding(c)
  (d/'source.json').write_text(json.dumps(source))
  result=subprocess.run([sys.executable,str(ROOT/'tools/m4/calibration.py'),str(d/'source.json'),'--output',str(d/'config.json')],capture_output=True);self.assertEqual(0,result.returncode,result.stderr)
  cfg=(d/'config.json').read_bytes()
  common=dict(participant=c['participant'],source_group='heldout-source',purpose='identity',label='enrolled',medium='live',consent_reference=c['consent_reference'],device=c['device'],date=c['date'],contract=c['alignment'])
  query=dict(common,id='query',split='test',session=c['session'],attempt=c['attempt'])
  enrollment=dict(common,id='enrollment',split='enrollment',session='enrollment-session',attempt='enrollment-attempt',source_group='enrollment-source')
  lock=sha((ROOT/'docs/models/model-lock.json').read_bytes());manifest=dict(schema=2,synthetic_only=True,model_lock_sha256=lock,records=[enrollment,query]);(d/'manifest.json').write_text(json.dumps(manifest))
  truth=dict(camera_session=c['camera_session'],attempt=c['attempt'],template_version=8,label='known',expected_template_id='synthetic-id')
  mapping=dict(schema='m4-candidate-map-v1',camera_session=c['camera_session'],candidates={c['rows'][0]['top_candidate']:'synthetic-id'})
  entry=dict(id='query')
  for kind,data in [('capture',raw),('mapping',json.dumps(mapping).encode()),('truth',json.dumps(truth).encode())]:
   name=kind+'.json';(d/name).write_bytes(data);entry[kind]=name;entry[kind+'_sha256']=sha(data)
  bundle=dict(config_sha256=sha(cfg),manifest_sha256=sha((d/'manifest.json').read_bytes()),rules=dict(window_ms=1000,stable_frames=2,stable_ms=100,max_gap_ms=1000),entries=[entry]);bundle['evaluation_freeze']=dict(config_sha256=bundle['config_sha256'],rules=bundle['rules'].copy(),manifest_sha256=sha(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()));(d/'bundle.json').write_text(json.dumps(bundle))
  return bundle,manifest,cfg,lock
 def test_actual_freeze_to_cli_report_and_no_overwrite(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d)
   cmd=[sys.executable,str(ROOT/'tools/m4/evaluate_identity_bundle.py'),str(d/'bundle.json'),'--manifest',str(d/'manifest.json'),'--config',str(d/'config.json'),'--output',str(d/'report.json'),'--freeze-sha256',sha(json.dumps(b['evaluation_freeze'],sort_keys=True,separators=(',',':')).encode())]
   result=subprocess.run(cmd,capture_output=True);self.assertEqual(0,result.returncode,result.stderr)
   raw=(d/'report.json').read_bytes();out=json.loads(raw);self.assertEqual(1,out['attempts']);self.assertFalse(out['formal_acceptance']);self.assertFalse(out['production_activation']);self.assertNotIn('synthetic-id',raw.decode())
   self.assertNotEqual(0,subprocess.run(cmd,capture_output=True).returncode);self.assertEqual(raw,(d/'report.json').read_bytes())
 def test_duplicate_presentation_is_not_two_independent_attempts(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d);m['records'].append(dict(m['records'][1],id='duplicate'))
   with self.assertRaises(ValueError):evaluate_bundle(b,m,c,d,l)
 def test_overlap_missing_attempt_and_wrong_source_fail(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d)
   config=json.loads(c);config['selection_groups']=group_hashes([m['records'][1]]);bad=json.dumps(config).encode();b2=copy.deepcopy(b);b2['config_sha256']=sha(bad)
   with self.assertRaises(ValueError):evaluate_bundle(b2,m,bad,d,l)
   b2=copy.deepcopy(b);b2['entries']=[]
   with self.assertRaises(ValueError):evaluate_bundle(b2,m,c,d,l)
   (d/'truth.json').write_text('{}')
   with self.assertRaises(ValueError):evaluate_bundle(b,m,c,d,l)

 def test_metadata_and_screen_rejected_after_refreezing_manifest(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d)
   for field in ('device','date','contract','medium'):
    mm=copy.deepcopy(m);mm['records'][1][field]='wrong';bb=copy.deepcopy(b);bb['evaluation_freeze']['manifest_sha256']=sha(json.dumps(mm,sort_keys=True,separators=(',',':')).encode())
    with self.assertRaises(ValueError):evaluate_bundle(bb,mm,c,d,l)
   capture=json.loads((d/'capture.json').read_bytes());capture.update(label='screen-static-self-unassigned-split',consent_reference='user-screen-photo-consent-20261114');raw=json.dumps(capture).encode();(d/'capture.json').write_bytes(raw);b['entries'][0]['capture_sha256']=sha(raw);m['records'][1]['consent_reference']=capture['consent_reference'];b['evaluation_freeze']['manifest_sha256']=sha(json.dumps(m,sort_keys=True,separators=(',',':')).encode())
   with self.assertRaises(ValueError):evaluate_bundle(b,m,c,d,l)
 def test_paths_and_rules_rejected(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d)
   for path in ('../secret.json',str(d.resolve()/'capture.json')):
    bb=copy.deepcopy(b);bb['entries'][0]['capture']=path
    with self.assertRaises(ValueError):evaluate_bundle(bb,m,c,d,l)
   b['rules']['window_ms']=99999
   with self.assertRaises(ValueError):evaluate_bundle(b,m,c,d,l)

 def test_rehashed_capture_and_config_cannot_replace_approved_model(self):
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);b,m,c,l=self.setup_files(d);capture=json.loads((d/'capture.json').read_bytes());config=json.loads(c)
   capture['assets']['m4/edgeface_xxs.json']['onnx_sha256']='f'*64
   config['binding']['edgeface_xxs_onnx']='f'*64
   raw=json.dumps(capture).encode();(d/'capture.json').write_bytes(raw);b['entries'][0]['capture_sha256']=sha(raw)
   config_raw=json.dumps(config).encode();b['config_sha256']=sha(config_raw);b['evaluation_freeze']['config_sha256']=sha(config_raw)
   with self.assertRaisesRegex(ValueError,'approved model lock'):evaluate_bundle(b,m,config_raw,d,l)
