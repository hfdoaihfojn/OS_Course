"""Install local probe APKs, execute real device tests, pull outputs, independently compare."""
from artifact_guard import verify,validate_apk
import argparse,datetime,hashlib,io,json,subprocess,tarfile,time
from pathlib import Path
import numpy as np
from contracts import metrics,softmax
ROOT=Path(__file__).resolve().parents[2];ASSETS=ROOT/'.local/m2/android-assets/m2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--adb',required=True);ap.add_argument('--serial',required=True);ap.add_argument('--camera-lab',action='store_true',help='Isolated diagnostic runtime regression; preserve historical M2 latest pointer')
 ap.add_argument('--diagnostic-app',type=Path);ap.add_argument('--diagnostic-output',type=Path);args=ap.parse_args()
 if (args.diagnostic_app or args.diagnostic_output) and not args.camera_lab:ap.error('isolated cameraLab options only')
 variant='cameraLab' if args.camera_lab else 'debug'
 package_id='com.faceoslab.diagnostic' if args.camera_lab else 'com.faceoslab'
 app_path=args.diagnostic_app or ROOT/f'app/build/outputs/apk/{variant}/app-{variant}.apk'
 test_path=ROOT/f'app/build/outputs/apk/androidTest/{variant}/app-{variant}-androidTest.apk'
 run_id=datetime.datetime.now().strftime('%Y%m%d-%H%M%S');out=(ROOT/'docs/evidence/m4/runtime-integration-20261204' if args.camera_lab else ROOT/'docs/evidence/m2')/('android-'+run_id);out=args.diagnostic_output or out;out.mkdir(parents=True)
 local=ROOT/'.local/m2/runs'/run_id;local.mkdir(parents=True)
 history=[]
 def adb(*a,timeout=180,check=True):
  r=subprocess.run([args.adb,'-s',args.serial,*a],capture_output=True,timeout=timeout)
  history.append({'args':list(a),'returncode':r.returncode,'stdout':r.stdout.decode('utf-8',errors='replace') if a[0]!='exec-out' else '<binary>','stderr':r.stderr.decode('utf-8',errors='replace')})
  (out/'commands.json').write_text(json.dumps(history,ensure_ascii=False,indent=2),encoding='utf-8')
  if check and r.returncode:raise RuntimeError(history[-1])
  return r.stdout
 try:
  gate=validate_apk(ROOT,ASSETS,test_path)
  (out/'asset-gate.json').write_text(json.dumps(gate,indent=2))
 except Exception as error:
  (out/'asset-gate.json').write_text(json.dumps({'pass':False,'error':str(error)},indent=2));raise
 suite=json.loads((ASSETS/'suite.json').read_text());reference_path=ROOT/suite['reference_npz']
 verify(reference_path,suite.get('reference_npz_sha256'))
 verify(ROOT/'docs/models/tolerances.json',suite.get('tolerances_sha256'))
 verify(ROOT/'docs/models/model-lock.json',suite.get('model_lock_sha256'))
 metadata={'run_id':run_id,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'git_status':subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),'resource_policy_sha256':sha(ROOT/'docs/models/resource-policy.json'),'reference_npz':suite['reference_npz'],'reference_npz_sha256':sha(reference_path),'suite_sha256':sha(ASSETS/'suite.json'),'apk':{}}
 metadata['tolerances']=json.loads((ROOT/'docs/models/tolerances.json').read_text(encoding='utf-8-sig'));metadata['tolerances_sha256']=sha(ROOT/'docs/models/tolerances.json');metadata['model_lock_sha256']=sha(ROOT/'docs/models/model-lock.json');metadata['model_lock']=json.loads((ROOT/'docs/models/model-lock.json').read_text())
 (out/'run-manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
 for name,path in [('app',app_path),('test',test_path)]:
  metadata['apk'][name]={'path':str(path.relative_to(ROOT)),'sha256':sha(path)}
  print('Installing',name,flush=True);print(adb('install','-r','-t',str(path)).decode('utf-8',errors='replace'),flush=True)
  package=package_id if name=='app' else package_id+'.test'
  remote=adb('shell','pm','path',package).decode().strip().splitlines()[0].removeprefix('package:')
  installed=adb('shell','sha256sum',remote).decode().split()[0]
  if installed!=metadata['apk'][name]['sha256']:raise ValueError('installed APK digest mismatch')
  metadata['apk'][name]['installed_path']=remote;metadata['apk'][name]['installed_sha256']=installed
  (out/'run-manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
 metadata['page_size']=adb('shell','getconf','PAGESIZE').decode().strip()
 metadata['model']=adb('shell','getprop','ro.product.model').decode().strip()
 (out/'run-manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Running actual model inference and lifecycle tests...',flush=True)
 result=adb('shell','am','instrument','-w','-r','-e','class','com.faceoslab.FixedInputModelTest',package_id+'.test/androidx.test.runner.AndroidJUnitRunner',timeout=300)
 (out/'instrumentation.txt').write_bytes(result);print(result.decode('utf-8',errors='replace'),flush=True)
 if b'Process crashed' in result:
  raise RuntimeError('instrumentation process crashed; no completed report for this invocation')
 payload=adb('exec-out','run-as',package_id,'tar','-cf','-','files/m2-results')
 with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
  for member in archive.getmembers():
   if not member.isfile():continue
   dest=local/Path(member.name).name
   with archive.extractfile(member) as f:dest.write_bytes(f.read())
 report=json.loads((local/'android-report.json').read_text());(out/'android-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 reference=np.load(reference_path)
 policy=json.loads((ROOT/'docs/models/tolerances.json').read_text(encoding='utf-8-sig'))
 resource_policy=json.loads((ROOT/'docs/models/resource-policy.json').read_text())
 comparisons=[];raw={};all_pass=report.get('all_pass',False) and b'OK (1 test)' in result
 for model in report['models']:
  for case in model['cases']:
   for i,o in enumerate(case.get('outputs',[])):
    actual=np.fromfile(local/o['file'],dtype='<f4').reshape(o['shape']);key=case['case']+f'__reference_{i}'
    ref=reference[key];cmp=metrics(ref,actual,policy['raw_fp32']['atol'],policy['raw_fp32']['rtol']);cmp.update({'case':case['case'],'output':o['name']});comparisons.append(cmp);all_pass &= cmp['pass'];raw[o['file']]=actual
    if model['id']=='edgeface_xxs':
     r,a=ref.ravel().astype(float),actual.ravel().astype(float);cmp['cosine_difference']=float(1-np.dot(r,a)/(np.linalg.norm(r)*np.linalg.norm(a)));all_pass &= abs(cmp['cosine_difference'])<=policy['embedding_cosine_difference_max']
    if model['id'].startswith('minifas'):
     cmp['probability']=metrics(softmax(ref),softmax(actual));cmp['class_equal']=int(ref.argmax())==int(actual.argmax());all_pass &= cmp['probability']['pass'] and cmp['class_equal']
  snapshots=[m for m in model['resource_snapshots'] if m['label'].startswith('reload_close_')][resource_policy['warmup_cycles_excluded']:]
  screen={'scope':'five post-warmup reload-close snapshots; smoke screen, not long-run leak proof'}
  if len(snapshots)==resource_policy['reload_cycles']-resource_policy['warmup_cycles_excluded']:
   for field,limit in [('fd_count',resource_policy['fd_delta_max']),('thread_count',resource_policy['thread_delta_max']),('native_heap_bytes',resource_policy['native_heap_delta_max_bytes']),('pss_kb',resource_policy['pss_delta_max_kb'])]:
    delta=snapshots[-1][field]-snapshots[0][field];screen[field+'_delta']=delta;screen[field+'_limit']=limit
    all_pass &= delta<=limit and all(s[field]>=0 for s in snapshots)
  else:all_pass=False
  model['resource_screening']=screen
 report['independent_reference_comparisons']=comparisons;report['all_checks_pass']=bool(all_pass)
 (out/'comparison-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 np.savez_compressed(out/'android-raw-outputs.npz',**raw)
 if not args.camera_lab:(ROOT/'docs/evidence/m2/latest-android-run.txt').write_text(out.name+'\n',encoding='utf-8')
 print('Saved',out,'all_checks_pass=',all_pass,flush=True)
 if not all_pass:raise SystemExit(1)
if __name__=='__main__':main()
