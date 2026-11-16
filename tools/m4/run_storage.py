"""Synthetic-only instrumentation; isolated DB and Keystore alias are cleaned by tests."""
import argparse,subprocess,json,hashlib,datetime,sys,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
from artifact_guard import validate_apk

def main():
 p=argparse.ArgumentParser();p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--pipeline-only',action='store_true');a=p.parse_args()
 out=ROOT/'docs/evidence/m4'/('storage-device-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
 apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk';test=ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
 gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',test)
 commands=[];trace_id=str(uuid.uuid4())
 def collect_trace():
  try:
   result=subprocess.run([a.adb,'-s',a.serial,'exec-out','run-as','com.faceoslab','cat','files/m4-pipeline-trace-'+trace_id+'.jsonl'],capture_output=True,timeout=10)
   (out/'pipeline-trace.jsonl').write_bytes(result.stdout)
   (out/'pipeline-trace-status.json').write_text(json.dumps(dict(run=trace_id,returncode=result.returncode,stderr=result.stderr.decode('utf-8','replace')),indent=2),encoding='utf-8')
  except subprocess.TimeoutExpired:
   (out/'pipeline-trace-status.json').write_text(json.dumps(dict(run=trace_id,status='trace export timeout')),encoding='utf-8')
 def adb(*args):
  try:r=subprocess.run([a.adb,'-s',a.serial,*args],capture_output=True,timeout=180)
  except subprocess.TimeoutExpired as error:
   (out/'timeout-partial.txt').write_bytes((error.stdout or b'')+(error.stderr or b''))
   (out/'timeout.json').write_text(json.dumps({'args':args,'timeout_seconds':180,'status':'not passed','cause':'unknown'},indent=2),encoding='utf-8')
   collect_trace()
   raise
  commands.append({'args':args,'returncode':r.returncode,'stdout':r.stdout.decode('utf-8','replace'),'stderr':r.stderr.decode('utf-8','replace')});(out/'commands.json').write_text(json.dumps(commands,ensure_ascii=False,indent=2),encoding='utf-8');r.check_returncode();return r.stdout
 manifest={'pipeline_only':a.pipeline_only,'time':datetime.datetime.now().astimezone().isoformat(),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'status':subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),'asset_gate':gate,'apk':{},'trace_run_id':trace_id,'scope':'Synthetic template persistence/deletion/key failures and model regression; no camera or real template'}
 for path,package in [(apk,'com.faceoslab'),(test,'com.faceoslab.test')]:
  adb('install','-r','-t',str(path));remote=adb('shell','pm','path',package).decode().strip().splitlines()[0].removeprefix('package:');sha=adb('shell','sha256sum',remote).decode().split()[0];assert sha==hashlib.sha256(path.read_bytes()).hexdigest();manifest['apk'][package]=sha
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 classes='com.faceoslab.M4SecurePipelineTest' if a.pipeline_only else 'com.faceoslab.M4StorageTest,com.faceoslab.M4ModelTest,com.faceoslab.M4PipelineTest,com.faceoslab.M4PolicyConfigurationTest,com.faceoslab.M4SecureCommitTest,com.faceoslab.M4SecurePipelineTest,com.faceoslab.M4CaptureContractTest'
 r=adb('shell','am','instrument','-w','-r','-e','traceRunId',trace_id,'-e','class',classes,'com.faceoslab.test/androidx.test.runner.AndroidJUnitRunner');(out/'instrumentation.txt').write_bytes(r);collect_trace();print(r.decode('utf-8','replace'));assert b'OK (' in r and b'FAILURES' not in r
 if a.pipeline_only:
  print('Saved targeted pipeline run',out);return
 (out/'model-report.json').write_bytes(adb('exec-out','run-as','com.faceoslab','cat','files/m4-model-report.json'))
 raw=adb('exec-out','run-as','com.faceoslab','cat','files/m4-contract-test.json')
 (out/'synthetic-capture.json').write_bytes(raw)
 mapping=adb('exec-out','run-as','com.faceoslab','cat','files/m4-contract-map-test.json')
 (out/'synthetic-mapping.json').write_bytes(mapping)
 parsed=json.loads(mapping);capture=json.loads(raw)
 if parsed['camera_session']!=capture['camera_session'] or any(r['top_candidate'] is not None and r['top_candidate'] not in parsed['candidates'] for r in capture['rows']):raise RuntimeError('synthetic mapping mismatch')
 if capture.get('capture_end_ms')!=500:raise RuntimeError('capture stop timestamp missing')
 from replay_pilot import sequence
 from calibration import replay_pad,evaluate
 data=json.loads(raw);seq=sequence(data,allow_synthetic=True);temporal=dict(samples=2,max_gap_ms=1000,window_ms=2000)
 replay=replay_pad(seq,temporal,.9,.2)
 counts=evaluate([dict(kind='pad',label='attack',score=None,sequence=seq)],.8,.1,.9,.2,temporal)
 (out/'cross-replay.json').write_text(json.dumps(dict(synthetic_only=True,replay=replay,counts=counts),indent=2),encoding='utf-8')
 if counts.get('pad/attack/live')!=1:raise RuntimeError('synthetic attack sequence miscounted')
 adb('shell','run-as','com.faceoslab','rm','files/m4-contract-test.json','files/m4-contract-map-test.json')
 print('Saved',out)
if __name__=='__main__':main()
