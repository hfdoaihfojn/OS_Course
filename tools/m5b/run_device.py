"""M5b single-slot deterministic transfer plus M5a regression; no camera/templates."""
import argparse,datetime,json,hashlib,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--split',action='store_true');p.add_argument('--cleanup',action='store_true');a=p.parse_args()
 out=ROOT/'docs/evidence/m5b'/('device-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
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
 if a.cleanup:
  adb('shell','am','force-stop','com.faceoslab')
  suites=[('cleanup','com.faceoslab.M5bCleanupTest',4),('m5b','com.faceoslab.M5bSharedSlotTest',4)]
 elif a.split:
  adb('shell','am','force-stop','com.faceoslab')
  suites=[('m5b','com.faceoslab.M5bSharedSlotTest',4),('m5a','com.faceoslab.M5aProtocolTest,com.faceoslab.M5aServiceBoundsTest,com.faceoslab.M5aRecoveryTest',5)]
 else:
  adb('shell','am','start','-W','-n','com.faceoslab/.MainActivity')
  suites=[('combined','com.faceoslab.M5bDeviceSuite',9)]
 for label,classes,count in suites:
  result=adb('shell','am','instrument','-w','-r','-e','class',classes,'com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner')
  (out/(label+'-instrumentation.txt')).write_bytes(result)
  (out/(label+'-logcat.txt')).write_bytes(adb('logcat','-d','-v','threadtime','-s','FaceOSIPC:I','FaceOSSlot:I','*:S'))
  print(result.decode('utf-8','replace'))
  if ('OK (%d tests)'%count).encode() not in result or b'FAILURES' in result:raise RuntimeError(label+' suite did not pass')
 files=['m5b-roundtrip.json','m5b-timeout.json','m5b-cancel.json','m5b-boundary.json','m5a-protocol-test.json','m5a-recovery-test.json']
 if a.cleanup:files=['m5b-cleanup-rejected.json','m5b-cleanup-local-failure.json','m5b-cleanup-proof-filter.json','m5b-cleanup-service-failure.json','m5b-roundtrip.json','m5b-timeout.json','m5b-cancel.json','m5b-boundary.json']
 for name in files:
  raw=adb('exec-out','run-as','com.faceoslab','cat','files/'+name);json.loads(raw)
  (out/name).write_bytes(raw)
 if a.cleanup:
  from audit_device import audit_boundary
  (out/'boundary-audit.json').write_text(json.dumps(audit_boundary(json.loads((out/'m5b-boundary.json').read_bytes())),indent=2),encoding='utf-8')
 adb('shell','run-as','com.faceoslab','rm',*['files/'+name for name in files])
 print('Evidence:',out)
if __name__=='__main__':main()
