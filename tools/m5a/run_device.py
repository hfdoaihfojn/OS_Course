"""M5a deterministic IPC + isolated M4 rollback tests. Only app test files/processes."""
import argparse,datetime,json,hashlib,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--closeout',action='store_true');a=p.parse_args()
 out=ROOT/'docs/evidence/m5a'/('device-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
 commands=[]
 def adb(*args,timeout=90):
  try:r=subprocess.run([a.adb,'-s',a.serial,*args],capture_output=True,timeout=timeout)
  except subprocess.TimeoutExpired as e:
   (out/'timeout-partial.txt').write_bytes((e.stdout or b'')+(e.stderr or b''));raise
  commands.append(dict(args=args,returncode=r.returncode,stdout=r.stdout.decode('utf-8','replace'),stderr=r.stderr.decode('utf-8','replace')))
  (out/'commands.json').write_text(json.dumps(commands,ensure_ascii=False,indent=2),encoding='utf-8');r.check_returncode();return r.stdout
 apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk';test=ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
 manifest=dict(time=datetime.datetime.now().astimezone().isoformat(),git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),worktree=subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),engine='deterministic integer only; no camera, model inference, or identity templates',asset_gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',test),apks={})
 for path,package in [(apk,'com.faceoslab'),(test,'com.faceoslab.test')]:
  adb('install','-r','-t',str(path));remote=adb('shell','pm','path',package).decode().strip().splitlines()[0].removeprefix('package:');digest=adb('shell','sha256sum',remote).decode().split()[0]
  if digest!=hashlib.sha256(path.read_bytes()).hexdigest():raise ValueError('installed APK mismatch')
  manifest['apks'][package]=digest
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 classes='com.faceoslab.M4CaptureRollbackTest,com.faceoslab.M4CaptureContractTest,com.faceoslab.M5aProtocolTest,com.faceoslab.M5aServiceBoundsTest'
 if a.closeout:classes='com.faceoslab.M5aProtocolTest,com.faceoslab.M5aServiceBoundsTest,com.faceoslab.M5aRecoveryTest'
 result=adb('shell','am','instrument','-w','-r','-e','class',classes,'com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner')
 (out/'instrumentation.txt').write_bytes(result)
 (out/'ipc-logcat.txt').write_bytes(adb('logcat','-d','-v','threadtime','-s','FaceOSIPC:I','*:S'))
 print(result.decode('utf-8','replace'))
 if b'OK (5 tests)' not in result or b'FAILURES' in result:raise RuntimeError('target suite did not pass')
 raw=adb('exec-out','run-as','com.faceoslab','cat','files/m5a-protocol-test.json');report=json.loads(raw)
 if report['engine']!='deterministic integer test; no models':raise ValueError('unexpected report')
 (out/'protocol-events.json').write_bytes(raw)
 if a.closeout:
  (out/'recovery-events.json').write_bytes(adb('exec-out','run-as','com.faceoslab','cat','files/m5a-recovery-test.json'))
  adb('shell','run-as','com.faceoslab','rm','files/m5a-protocol-test.json','files/m5a-recovery-test.json')
 else:
  raw=adb('exec-out','run-as','com.faceoslab','cat','files/m4-contract-test.json');capture=json.loads(raw)
  if capture.get('synthetic_only') is not True:raise ValueError('not synthetic')
  (out/'m4-synthetic-capture.json').write_bytes(raw)
  (out/'m4-synthetic-map.json').write_bytes(adb('exec-out','run-as','com.faceoslab','cat','files/m4-contract-map-test.json'))
  adb('shell','run-as','com.faceoslab','rm','files/m5a-protocol-test.json','files/m4-contract-test.json','files/m4-contract-map-test.json')
 print('Evidence:',out)
if __name__=='__main__':main()
