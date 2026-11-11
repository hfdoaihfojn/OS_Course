import unittest,tempfile,json,hashlib,zipfile
from pathlib import Path
from artifact_guard import publish_validated,validate_apk,digest
class PublicationTests(unittest.TestCase):
 def test_failed_numeric_keeps_approved(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);stage=r/'stage';stage.mkdir();dest=r/'approved';dest.mkdir()
   for name in ['suite.json','model.onnx']:(stage/name).write_bytes(b'failed');(dest/name).write_bytes(b'approved')
   spec=r/'ModelSpec.json';spec.write_bytes(b'old');lock=r/'model-lock.json';lock.write_bytes(b'locked')
   with self.assertRaises(ValueError):publish_validated(False,stage,dest,spec,b'failed')
   self.assertEqual(spec.read_bytes(),b'old');self.assertEqual(lock.read_bytes(),b'locked')
   for p in dest.iterdir():self.assertEqual(p.read_bytes(),b'approved')
 def gate(self,mode):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);assets=r/'assets';assets.mkdir();models=r/'docs/models';models.mkdir(parents=True);ref=r/'ref.npz';ref.write_bytes(b'reference');h=hashlib.sha256(b'model').hexdigest()
   (models/'model-lock.json').write_text(json.dumps({'models':[{'id':'test','converted_onnx_sha256':h}]}));(models/'tolerances.json').write_text(json.dumps({'raw_fp32':{'atol':.001,'rtol':.001}}))
   suite={'reference_npz':'ref.npz','reference_npz_sha256':digest(ref),'tolerances_sha256':digest(models/'tolerances.json'),'model_lock_sha256':digest(models/'model-lock.json'),'atol':.001,'rtol':.001,'models':[{'id':'test','onnx_sha256':h}],'cases':[]}
   b=json.dumps(suite).encode();(assets/'suite.json').write_bytes(b);apk=r/'test.apk'
   with zipfile.ZipFile(apk,'w') as z:z.writestr('assets/m2/suite.json',b'{}' if mode=='old' else b);z.writestr('assets/m2/test.onnx',b'wrong' if mode=='model' else b'model')
   if mode=='pass':self.assertTrue(validate_apk(r,assets,apk)['pass'])
   else:
    with self.assertRaises(ValueError):validate_apk(r,assets,apk)
 def test_old_apk_suite_rejected(self):self.gate('old')
 def test_wrong_apk_model_rejected(self):self.gate('model')
 def test_matching_apk_passes(self):self.gate('pass')
