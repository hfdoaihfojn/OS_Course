import unittest,json,hashlib,copy
from pathlib import Path
from import_pad_capture import convert
class ImportPadTest(unittest.TestCase):
 def fixture(self):
  raw=(Path(__file__).resolve().parents[2]/'docs/evidence/m4/storage-device-20261116-190344/synthetic-capture.json').read_bytes();d=json.loads(raw)
  plan={k:d[k] for k in ('session','attempt','participant','consent_reference')}
  plan.update(id='synthetic-record',source_group='synthetic-source',split='development',label='live',capture_sha256=hashlib.sha256(raw).hexdigest(),assets_sha256=hashlib.sha256(json.dumps(d['assets'],sort_keys=True,separators=(',',':')).encode()).hexdigest())
  return raw,plan
 def test_all_rows_including_cancellation_and_original_session_retained(self):
  raw,p=self.fixture();out=convert(raw,p,True);self.assertTrue(out['synthetic_only']);self.assertEqual(3,len(out['record']['sequence']));self.assertIsNone(out['record']['sequence'][-1]['score']);self.assertTrue(all(f['session']==p['session'] for f in out['record']['sequence']))
 def test_no_implicit_synthetic_or_wrong_binding(self):
  raw,p=self.fixture()
  with self.assertRaises(ValueError):convert(raw,p)
  for k in ('capture_sha256','assets_sha256','session','attempt','participant','consent_reference','label','split'):
   bad=copy.deepcopy(p);bad[k]='wrong'
   with self.assertRaises(ValueError):convert(raw,bad,True)
