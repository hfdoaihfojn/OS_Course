"""Run only synthetic alignment instrumentation; no camera, no template database."""
import argparse,datetime,hashlib,json,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);a=p.parse_args()
 out=ROOT/'docs/evidence/m4'/('alignment-device-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
 commands=[]
 def adb(*args):
  r=subprocess.run([a.adb,'-s',a.serial,*args],capture_output=True,timeout=180)
  commands.append({'args':args,'code':r.returncode,'stdout':r.stdout.decode('utf-8','replace'),'stderr':r.stderr.decode('utf-8','replace')});(out/'commands.json').write_text(json.dumps(commands,indent=2),encoding='utf-8');r.check_returncode();return r.stdout
 apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk';test=ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
 gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',test)
 fixture=ROOT/'app/src/test/resources/m4';digests={}
 with zipfile.ZipFile(test) as z:
  for name in ['source.rgb','reference.txt',*[f'warp-{i}.rgb' for i in range(4)],'manifest.json']:
   data=z.read('assets/m4alignment/'+name);assert data==(fixture/name).read_bytes();digests[name]=hashlib.sha256(data).hexdigest()
 lock=json.loads((ROOT/'docs/models/model-lock.json').read_text());edge=next(x for x in lock['models'] if x['id']=='edgeface_xxs')
 with zipfile.ZipFile(apk) as z:assert hashlib.sha256(z.read('assets/m4/edgeface_xxs.onnx')).hexdigest()==edge['converted_onnx_sha256']
 manifest={'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'asset_gate':gate,'fixture_sha256':digests,'apk_sha256':{}}
 for path,package in [(apk,'com.faceoslab'),(test,'com.faceoslab.test')]:
  adb('install','-r','-t',str(path));remote=adb('shell','pm','path',package).decode().strip().splitlines()[0].removeprefix('package:');sha=adb('shell','sha256sum',remote).decode().split()[0];assert sha==hashlib.sha256(path.read_bytes()).hexdigest();manifest['apk_sha256'][package]=sha
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 r=adb('shell','am','instrument','-w','-r','-e','class','com.faceoslab.M4AlignmentTest','com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner');(out/'instrumentation.txt').write_bytes(r);assert b'OK (1 test)' in r
 for name in ['m4-alignment.json',*[f'm4-alignment-{i}.rgb' for i in range(4)]]:(out/name).write_bytes(adb('exec-out','run-as','com.faceoslab','cat','files/'+name))
 result=subprocess.run([sys.executable,str(ROOT/'tools/m4/alignment_check.py'),'--results',str(out)],capture_output=True)
 (out/'desktop-check.txt').write_bytes(result.stdout+result.stderr);print('Saved',out);print(result.stdout.decode('utf-8','replace'));result.check_returncode()
if __name__=='__main__':main()
