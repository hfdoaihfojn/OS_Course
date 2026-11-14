"""M3 synthetic/fault suite; real-camera recovery is explicit opt-in, empty wall only."""
import argparse,datetime,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--camera-wall-ready',action='store_true',help='Operator confirms front camera aimed at empty wall; enable actual CameraX recovery test');args=p.parse_args()
 stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S');out=ROOT/'docs/evidence/m3'/('quality-device-'+stamp);out.mkdir(parents=True)
 history=[]
 def adb(*command,timeout=180):
  try:r=subprocess.run([args.adb,'-s',args.serial,*command],capture_output=True,timeout=timeout)
  except subprocess.TimeoutExpired as error:
   (out/'timeout-partial.txt').write_bytes((error.stdout or b'')+(error.stderr or b''))
   (out/'timeout.json').write_text(json.dumps({'args':command,'timeout_seconds':timeout,'status':'not passed','cause':'unknown'},indent=2),encoding='utf-8')
   raise
  history.append({'args':list(command),'returncode':r.returncode,'stdout':r.stdout.decode('utf-8','replace'),'stderr':r.stderr.decode('utf-8','replace')})
  (out/'commands.json').write_text(json.dumps(history,ensure_ascii=False,indent=2),encoding='utf-8')
  if r.returncode:raise RuntimeError(history[-1])
  return r.stdout
 gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk')
 manifest={'time':datetime.datetime.now().astimezone().isoformat(),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'git_status':subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),'asset_gate':gate,'scope':('Synthetic/fault/geometry/profile plus actual CameraX recovery on empty wall; no images saved.' if args.camera_wall_ready else 'Synthetic/fault/geometry/profile instrumentation. No real camera images.'),'apk':{},'source_sha256':{}}
 for base in ['app/src','tools/m3']:
  for f in (ROOT/base).rglob('*'):
   if f.is_file() and f.suffix in ('.kt','.py','.xml'):manifest['source_sha256'][f.relative_to(ROOT).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
 for name,path,package in [('app','app/build/outputs/apk/debug/app-debug.apk','com.faceoslab'),('test','app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk','com.faceoslab.test')]:
  apk=ROOT/path;expected=hashlib.sha256(apk.read_bytes()).hexdigest();print('Installing',name,flush=True);adb('install','-r','-t',str(apk))
  remote=adb('shell','pm','path',package).decode().strip().splitlines()[0].removeprefix('package:');actual=adb('shell','sha256sum',remote).decode().split()[0];assert expected==actual
  manifest['apk'][name]={'sha256':actual,'installed_path':remote}
 manifest['device']=adb('shell','getprop','ro.product.model').decode().strip()
 (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 adb('shell','am','start','-W','-n','com.faceoslab/.MainActivity')
 classes=','.join('com.faceoslab.'+n for n in ['M3CoordinateTest','M3ReliabilityTest','M3ReplayTest','M3ProfileTest'])
 if args.camera_wall_ready:classes+=',com.faceoslab.M3CameraRecoveryTest'
 print('Running tests; actual camera recovery enabled:',args.camera_wall_ready,flush=True)
 result=adb('shell','am','instrument','-w','-r','-e','class',classes,'-e','cameraWallReady',str(args.camera_wall_ready).lower(),'com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner',timeout=300)
 (out/'instrumentation.txt').write_bytes(result)
 (out/'events.txt').write_bytes(adb('logcat','-d','-v','threadtime','FaceOSFrame:I','AndroidRuntime:E','*:S'))
 print(result.decode('utf-8','replace'),flush=True)
 if b'FAILURES' in result or b'OK (' not in result:raise RuntimeError('Instrumentation failed; see '+str(out))
 (out/'profile.json').write_bytes(adb('exec-out','run-as','com.faceoslab','cat','files/m3-profile.json'))
 print('Saved',out,flush=True)
if __name__=='__main__':main()
