"""Fail closed; never overwrite an approved artifact before validating its replacement."""
import hashlib,os,tempfile
from pathlib import Path

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def verify(path,expected):
 if not expected or digest(path)!=expected:raise ValueError('missing or mismatched approved SHA-256')
def publish(destination,expected,writer):
 destination=Path(destination)
 if not expected:raise ValueError('missing approved SHA-256')
 fd,name=tempfile.mkstemp(prefix=destination.stem+'-',suffix='.onnx',dir=destination.parent);os.close(fd);temporary=Path(name)
 try:
  writer(temporary);verify(temporary,expected);os.replace(temporary,destination)
 finally:
  temporary.unlink(missing_ok=True)


def publish_validated(passed,staging,destination,spec_path,spec_bytes):
 if not passed:raise ValueError('numerical validation failed; staged assets not published')
 import shutil
 destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
 for source in Path(staging).iterdir():
  if source.name!='suite.json':shutil.copyfile(source,destination/source.name)
 Path(spec_path).write_bytes(spec_bytes)
 shutil.copyfile(Path(staging)/'suite.json',destination/'suite.json')

def validate_apk(root,assets,apk):
 import json,zipfile
 root=Path(root);assets=Path(assets);suite_bytes=(assets/'suite.json').read_bytes();suite=json.loads(suite_bytes)
 verify(root/suite['reference_npz'],suite.get('reference_npz_sha256'))
 verify(root/'docs/models/tolerances.json',suite.get('tolerances_sha256'))
 verify(root/'docs/models/model-lock.json',suite.get('model_lock_sha256'))
 lock=json.loads((root/'docs/models/model-lock.json').read_text());policy=json.loads((root/'docs/models/tolerances.json').read_text(encoding='utf-8-sig'))
 if suite['atol']!=policy['raw_fp32']['atol'] or suite['rtol']!=policy['raw_fp32']['rtol']:raise ValueError('suite tolerance values differ')
 models={m['id']:m for m in lock['models']}
 if set(models)!={m['id'] for m in suite['models']}:raise ValueError('model set differs')
 with zipfile.ZipFile(apk) as z:
  if z.read('assets/m2/suite.json')!=suite_bytes:raise ValueError('APK suite differs from host suite')
  for spec in suite['models']:
   expected=models[spec['id']]['converted_onnx_sha256']
   if spec['onnx_sha256']!=expected or hashlib.sha256(z.read('assets/m2/'+spec['id']+'.onnx')).hexdigest()!=expected:raise ValueError('APK model differs from approved lock')
  for case in suite['cases']:
   for filename,expected in [(case['input_file'],case['input_sha256'])]+[(o['file'],o['sha256']) for o in case['outputs']]:
    if hashlib.sha256(z.read('assets/m2/'+filename)).hexdigest()!=expected:raise ValueError('APK fixture differs')
 return {'pass':True,'suite_sha256':hashlib.sha256(suite_bytes).hexdigest(),'apk_sha256':digest(apk),'reference_npz':suite['reference_npz'],'reference_npz_sha256':suite['reference_npz_sha256']}
