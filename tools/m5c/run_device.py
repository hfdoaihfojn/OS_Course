"""Concentrated synthetic tests only; no camera or actual templates."""
import argparse,datetime,json,hashlib,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);mode=p.add_mutually_exclusive_group();mode.add_argument('--closeout',action='store_true');mode.add_argument('--rgb-k1',action='store_true');a=p.parse_args()
 out=ROOT/'docs/evidence/m5c'/('device-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
 commands=[]
 def adb(*args,timeout=90,required=True):
  try:r=subprocess.run([a.adb,'-s',a.serial,*args],capture_output=True,timeout=timeout)
  except subprocess.TimeoutExpired as e:
   (out/'timeout-partial.txt').write_bytes((e.stdout or b'')+(e.stderr or b''));raise
  commands.append(dict(args=args,returncode=r.returncode,stdout=r.stdout.decode('utf-8','replace'),stderr=r.stderr.decode('utf-8','replace')))
  (out/'commands.json').write_text(json.dumps(commands,ensure_ascii=False,indent=2),encoding='utf-8')
  if required:r.check_returncode()
  return r
 apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk';test=ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
 manifest=dict(time=datetime.datetime.now().astimezone().isoformat(),git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),worktree=subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),scope=('K1 synthetic RGB model parity and byte-transport regression' if a.rgb_k1 else 'M5c closeout controlled callbacks plus M5c regression; no camera/templates' if a.closeout else 'M5b preparation plus M5c synthetic only; no camera/templates'),asset_gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',test),apks={})
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 for path,package in [(apk,'com.faceoslab'),(test,'com.faceoslab.test')]:
  install=adb('install','-r','-t',str(path));
  if b'Success' not in install.stdout:raise ValueError('install failed')
  remote=adb('shell','pm','path',package).stdout.decode().strip().splitlines()[0].removeprefix('package:')
  digest=adb('shell','sha256sum',remote).stdout.decode().split()[0]
  if digest!=hashlib.sha256(path.read_bytes()).hexdigest():raise ValueError('installed APK mismatch')
  manifest['apks'][package]=digest
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 adb('shell','am','force-stop','com.faceoslab')
 adb('shell','am','start','-W','-n','com.faceoslab/.MainActivity')
 results={}
 suites=[('closeout','com.faceoslab.M5cCloseTest',4),('m5c','com.faceoslab.M5cPoolTest',4)] if a.closeout else [('preparation','com.faceoslab.M5bCleanupTest',5),('m5c','com.faceoslab.M5cPoolTest',4)]
 if a.rgb_k1:suites=[('rgb-local','com.faceoslab.RgbModelIpcTest#localReferences',1),('rgb','com.faceoslab.RgbModelIpcTest#compareNamedOutputsAcrossProcessesAndM2Reference',1),('m5c','com.faceoslab.M5cPoolTest',4)]
 for label,classes,count in suites:
  raw=adb('shell','am','instrument','-w','-r','-e','class',classes,'com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner').stdout
  (out/(label+'-instrumentation.txt')).write_bytes(raw);print(raw.decode('utf-8','replace'),flush=True)
  marker=('OK (1 test)' if count==1 else 'OK (%d tests)'%count).encode()
  results[label]=(marker in raw and b'FAILURES' not in raw)
 (out/'logcat.txt').write_bytes(adb('logcat','-d','-v','threadtime','-s','FaceOSSlot:I','FaceOSPool:I','FaceOSRgb:I','*:S').stdout)
 files=['m5b-cleanup-'+n+'.json' for n in ['rejected','local-failure','proof-filter','service-failure','nonfresh']]+['m5c-'+n+'.json' for n in ['k1','k2','missing-ack','close-race','executor-local']]
 if a.closeout:files=['m5c-close-'+n+'.json' for n in ['pending-registration','local-failure','bind-failure','no-result']]+['m5c-'+n+'.json' for n in ['k1','k2','missing-ack','close-race','executor-local']]
 if a.rgb_k1:files=['m5c-rgb-local.json','m5c-rgb-k1.json']+['m5c-'+n+'.json' for n in ['k1','k2','missing-ack','close-race','executor-local']]
 backed=[]
 for name in files:
  r=adb('exec-out','run-as','com.faceoslab','cat','files/'+name,required=False)
  if r.returncode:continue
  (out/name).write_bytes(r.stdout);json.loads(r.stdout);backed.append(name)
 (out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
 # Exact synthetic fixture files only, after verified byte-identical backup. No identity files.
 for name in backed:
  again=adb('exec-out','run-as','com.faceoslab','cat','files/'+name).stdout
  if again!=(out/name).read_bytes():raise ValueError('backup changed '+name)
 if backed:adb('shell','run-as','com.faceoslab','rm',*['files/'+n for n in backed])
 print('Evidence:',out,flush=True)
 if set(backed)!=set(files):raise RuntimeError('missing requested evidence')
 if not all(results.values()):raise RuntimeError('failed suite retained; see raw logs')
if __name__=='__main__':main()
