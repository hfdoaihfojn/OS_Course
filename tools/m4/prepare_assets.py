from pathlib import Path
import json,hashlib,shutil
ROOT=Path(__file__).resolve().parents[2]
specs=json.loads((ROOT/'docs/models/ModelSpec.json').read_text(encoding='utf-8'))
locks={x['id']:x for x in json.loads((ROOT/'docs/models/model-lock.json').read_text(encoding='utf-8'))['models']}
selected=[x for x in specs if x['id'] in ('edgeface_xxs','minifas_v2')]
for spec in selected:
 source=ROOT/'.local/m2/android-assets/m2'/ (spec['id']+'.onnx')
 assert hashlib.sha256(source.read_bytes()).hexdigest()==spec['onnx_sha256']==locks[spec['id']]['converted_onnx_sha256']
for spec in selected:
 out=ROOT/'.local/m3/assets/m4';out.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(ROOT/'.local/m2/android-assets/m2'/(spec['id']+'.onnx'),out/(spec['id']+'.onnx'))
 (out/(spec['id']+'.json')).write_text(json.dumps(spec),encoding='utf-8')
print('Verified and prepared two approved M4 assets; model-lock unchanged')
