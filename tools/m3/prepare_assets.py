from pathlib import Path
import json,hashlib,shutil
ROOT=Path(__file__).resolve().parents[2]
spec=next(x for x in json.loads((ROOT/'docs/models/ModelSpec.json').read_text()) if x['id']=='scrfd_500m_kps')
lock=next(x for x in json.loads((ROOT/'docs/models/model-lock.json').read_text())['models'] if x['id']=='scrfd_500m_kps')
source=ROOT/'.local/m2/android-assets/m2/scrfd_500m_kps.onnx'
assert hashlib.sha256(source.read_bytes()).hexdigest()==spec['onnx_sha256']==lock['converted_onnx_sha256']
out=ROOT/'.local/m3/assets/m3';out.mkdir(parents=True,exist_ok=True)
shutil.copyfile(source,out/'scrfd.onnx');(out/'spec.json').write_text(json.dumps(spec))
print('SCRFD asset verified',spec['onnx_sha256'])
