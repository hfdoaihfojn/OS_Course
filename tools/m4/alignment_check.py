"""Synthetic official alignment + original-framework/ORT/Android comparison. No real data."""
from pathlib import Path
import sys,json,hashlib,shutil,argparse,subprocess,datetime
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from export_validate import load_torch,upstream_preprocess,session

def _require(condition,message):
 if not condition:raise AssertionError(message)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate_capture(actual,directory):
 _require(actual.get('synthetic_only') is True, 'alignment validation failed')
 cases=actual['cases'];_require(len(cases)==4 and sorted(c['index'] for c in cases)==[0,1,2,3], 'alignment validation failed')
 for case in cases:
  vector=np.asarray(case['embedding'],dtype=np.float32)
  _require(vector.shape==(512,) and np.isfinite(vector).all() and abs(float(np.linalg.norm(vector))-1)<1e-5, 'alignment validation failed')
  _require((directory/f"m4-alignment-{case['index']}.rgb").stat().st_size==112*112*3, 'alignment validation failed')

def main():
 p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--results',type=Path);a=p.parse_args()
 fixture=ROOT/'app/src/test/resources/m4'
 manifest=json.loads((fixture/'manifest.json').read_text())
 for name,digest in manifest['files'].items():_require(sha(fixture/name)==digest, 'alignment validation failed')
 for name,digest in manifest['reference_sources'].items():_require(sha(ROOT/name)==digest, 'alignment validation failed')
 if a.prepare:
  out=ROOT/'.local/m2/android-assets/m4alignment';out.mkdir(exist_ok=True)
  for name in ['source.rgb','reference.txt',*[f'warp-{i}.rgb' for i in range(4)],'manifest.json']:shutil.copyfile(fixture/name,out/name)
  print('Prepared SHA-checked synthetic fixtures');return
 _require(a.results, 'alignment validation failed')
 policy=json.loads((ROOT/'docs/models/tolerances.json').read_text());tol=policy['raw_fp32']
 lock=json.loads((ROOT/'docs/models/model-lock.json').read_text());entry=next(x for x in lock['models'] if x['id']=='edgeface_xxs')
 weight=ROOT/'.local/m2/weights'/entry['file'];onnx=ROOT/'.local/m2/android-assets/m2/edgeface_xxs.onnx'
 _require(sha(weight)==entry['sha256'], 'alignment validation failed');_require(sha(onnx)==entry['converted_onnx_sha256'], 'alignment validation failed')
 torch.set_num_threads(1);model=load_torch('edgeface_xxs',weight);ort=session(onnx)
 actual=json.loads((a.results/'m4-alignment.json').read_text());validate_capture(actual,a.results);records=[];passed=True;raw={}
 def normalize(x):return x/np.linalg.norm(x.astype(np.float64))
 def compare(x,y):
  delta=np.abs(x-y);ok=bool(np.isfinite(x).all() and np.isfinite(y).all() and np.all(delta<=tol['atol']+tol['rtol']*np.abs(y)))
  return {'pass':ok,'max_abs':float(delta.max())}
 for case in actual['cases']:
  i=case['index'];warp=np.frombuffer((a.results/f'm4-alignment-{i}.rgb').read_bytes(),np.uint8).reshape(112,112,3)
  official=np.frombuffer((fixture/f'warp-{i}.rgb').read_bytes(),np.uint8).reshape(112,112,3)
  pixels=int(np.abs(warp.astype(int)-official.astype(int)).max());_require(pixels<=manifest['pixel_max_error_limit'], 'alignment validation failed')
  tensor=upstream_preprocess('edgeface_xxs',warp,None)
  with torch.no_grad():reference=model(torch.from_numpy(tensor)).numpy().reshape(-1)
  desktop=ort.run(None,{ort.get_inputs()[0].name:tensor})[0].reshape(-1)
  android=np.array(case['embedding'],np.float32);_require(android.shape==(512,), 'alignment validation failed')
  raw[f'case{i}_torch']=reference;raw[f'case{i}_ort']=desktop;raw[f'case{i}_android']=android;raw[f'case{i}_input']=tensor
  raw_result=compare(desktop,reference);norm_result=compare(android,normalize(reference));cos=abs(1-float(np.dot(normalize(android).astype(float),normalize(reference).astype(float))))
  with torch.no_grad():official_feature=model(torch.from_numpy(upstream_preprocess('edgeface_xxs',official,None))).numpy().reshape(-1)
  raw[f'case{i}_official_torch']=official_feature
  official_delta=compare(android,normalize(official_feature))
  exact=i in (0,3)
  ok=raw_result['pass'] and norm_result['pass'] and cos<=policy['embedding_cosine_difference_max'] and (not exact or pixels==0 and official_delta['pass'])
  passed &= ok
  records.append({'index':i,'pixel_max_error':pixels,'same_warp_ort_vs_torch':raw_result,'android_extract_vs_same_warp_torch':norm_result,'cosine_difference':cos,'official_full_chain':official_delta,'official_full_chain_gate':exact,'noninteger_note':'Noninteger OpenCV vs exact-bilinear embedding difference diagnostic only; no new tolerance inferred','pass':bool(ok)})
 np.savez(a.results/'alignment-raw.npz',**raw)
 report={'time':datetime.datetime.now().astimezone().isoformat(),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'synthetic_only':True,'model_lock':entry,'tolerances':policy,'fixture_manifest_sha256':sha(fixture/'manifest.json'),'script_sha256':sha(Path(__file__)),'cases':records,'pass':bool(passed)}
 (a.results/'alignment-comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));_require(passed, 'alignment validation failed')
if __name__=='__main__':main()
