"""Repeat the approved Redmi K=1 fixture; archive failures before evaluating the gate."""
import hashlib
import argparse
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from audit_device import audit

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'com.faceoslab'
RUNNER = PACKAGE + '.test/androidx.test.runner.AndroidJUnitRunner'


def run(adb, serial, out, k=1):
    out.mkdir(parents=True, exist_ok=False)
    def command(*args, timeout=30):
        return subprocess.check_output([adb, '-s', serial, *args], timeout=timeout)
    def shell(*args):
        return command('shell', *args)

    approved = json.loads((ROOT/'docs/evidence/m5c/device-20261118-113353/manifest.json').read_bytes())
    config = {'runner_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'tested_source':approved['git_head'],
              'model_lock_sha256':hashlib.sha256((ROOT/'docs/models/model-lock.json').read_bytes()).hexdigest(),
              'suite_sha256':approved['asset_gate']['suite_sha256'], 'apks':{}, 'device':shell('getprop','ro.build.fingerprint').decode().strip()}
    if k==2:
        k1=out.parent/'device-02'
        for n in (1,2,3):
            a=json.loads((k1/f'round-{n}'/'audit.json').read_bytes())
            if not a['ledger']['pass_audit'] or a['memory_pressure_exit']:
                raise ValueError('K1 preflight missing')
        sys.path.insert(0,str(ROOT/'tools/m2'))
        from artifact_guard import validate_apk
        apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk'
        test=ROOT/'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
        gate=validate_apk(ROOT,ROOT/'.local/m2/android-assets/m2',test)
        if gate['suite_sha256']!=config['suite_sha256']:
            raise ValueError('model asset contract changed')
        config.update(tested_source=config['runner_head'],k=k,asset_gate=gate)
        approved['apks']={}
        for package,path in [(PACKAGE,apk),(PACKAGE+'.test',test)]:
            installed=command('install','-r','-t',str(path))
            if b'Success' not in installed:
                raise ValueError('install failed')
            approved['apks'][package]=hashlib.sha256(path.read_bytes()).hexdigest()
    for package, expected in approved['apks'].items():
        path = shell('pm','path',package).decode().splitlines()[0].removeprefix('package:')
        digest = shell('sha256sum',path).decode().split()[0]
        if digest != expected:
            raise ValueError('installed artifact differs: ' + package)
        config['apks'][package] = digest
    (out/'manifest.json').write_text(json.dumps(config,indent=2))

    def snapshot(folder, suffix):
        for name, args in [('battery',['dumpsys','battery']),('thermal',['dumpsys','thermalservice']),
                           ('mem',['cat','/proc/meminfo']),('exits',['dumpsys','activity','exit-info',PACKAGE])]:
            (folder/(name+'-'+suffix+'.txt')).write_bytes(shell(*args))

    def instrument(folder, method):
        args = ['shell','am','instrument','-w','-r','-e','class',
                PACKAGE+'.RgbModelIpcTest#'+method,RUNNER]
        try:
            raw = command(*args,timeout=110)
        except subprocess.TimeoutExpired as exc:
            (folder/'instrumentation.txt').write_bytes(exc.output or b'')
            raise
        (folder/'instrumentation.txt').write_bytes(raw)
        if b'OK (1 test)' not in raw or b'FAILURES' in raw:
            raise ValueError('instrumentation failed')

    instrument(out,'localReferences')
    local = command('exec-out','run-as',PACKAGE,'cat','files/m5c-rgb-local.json')
    (out/'local-reference.json').write_bytes(local)
    history = []
    for i in range(1,4 if k==1 else 2):
        folder = out/f'round-{i}'
        folder.mkdir()
        # Each finished instrumentation can drop the app out of the foreground.
        launch=shell('am','start','-W','-n',PACKAGE+'/.MainActivity')
        (folder/'foreground-start.txt').write_bytes(launch)
        if b'Status: ok' not in launch:
            raise ValueError('foreground precondition failed')
        snapshot(folder,'before')
        battery=(folder/'battery-before.txt').read_text()
        if not re.search(r'(USB|AC) powered: true',battery):
            raise ValueError('external power unavailable')
        finished = threading.Event()
        paired_rows=[]
        sampling_errors=[]
        def paired():
            try:
                with (folder/'paired-meminfo.txt').open('wb') as stream:
                    while not finished.is_set():
                        start=time.monotonic_ns()
                        samples={}
                        for package in (PACKAGE, PACKAGE+':ai'):
                            data=shell('dumpsys','meminfo',package)
                            stream.write(f'\nHOST_NS {time.monotonic_ns()} {package}\n'.encode()+data)
                            value=re.search(rb'TOTAL PSS:\s*([0-9,]+)',data)
                            pid=re.search(rb'MEMINFO in pid (\d+)',data)
                            if value and pid:
                                samples[package]=(int(pid[1]),int(value[1].replace(b',',b'')))
                        if len(samples)==2:
                            paired_rows.append(dict(start_ns=start,end_ns=time.monotonic_ns(),
                                                    processes=samples,combined_kib=sum(v[1] for v in samples.values())))
                        finished.wait(.35)
            except Exception as exc:
                sampling_errors.append(str(exc))
        thread=threading.Thread(target=paired)
        thread.start()
        try:
            instrument(folder,'compareNamedOutputsAcrossProcessesAndM2Reference' if k==1 else 'twoSlotsOneConsumer')
        finally:
            finished.set()
            thread.join()
            snapshot(folder,'after')
            (folder/'service-log.txt').write_bytes(command('logcat','-d','-v','threadtime','-s','FaceOSRgb:I','FaceOSPool:I','*:S'))
            raw=subprocess.run([adb,'-s',serial,'exec-out','run-as',PACKAGE,'cat',f'files/m5c-rgb-k{k}.json'],capture_output=True)
            (folder/'fixture.json').write_bytes(raw.stdout)
        payload=json.loads(raw.stdout)
        events=payload['events']
        ledger=audit(events,k)
        session=events[0]['session']
        pid=next(e['remote_pid'] for e in events if e['state']=='REMOTE_READY')
        if len(payload['cases'])!=4 or any(c['local']!=c['remote'] for c in payload['cases']):
            raise ValueError('numerical mismatch')
        samples=[dict(re.findall(r'(stage|pss_kib|fds|threads)=(\S+)',line))
                 for line in (folder/'service-log.txt').read_text().splitlines()
                 if 'FaceOSRgb' in line and 'session='+session+' ' in line]
        if not samples or samples[-1]['stage']!='closed':
            raise ValueError('service closure evidence missing')
        pss=[int(x['pss_kib']) for x in samples if x['stage']=='run_finished']
        if len(pss)!=ledger['remote_results']:
            raise ValueError('missing inference samples')
        paired_valid=[r for r in paired_rows if r['processes'][PACKAGE+':ai'][0]==pid
                      and r['processes'][PACKAGE][0]==events[0]['pid']]
        (folder/'paired.json').write_text(json.dumps({'samples':paired_valid,'errors':sampling_errors},indent=2))
        if sampling_errors or not paired_valid:
            raise ValueError('paired resource sampling incomplete')
        exits=(folder/'exits-after.txt').read_text()
        killed=any(re.search(r'\bpid='+str(pid)+r'\b',item) and 'normal_mem_pressure' in item
                   for item in exits.split('ApplicationExitInfo #'))
        result=dict(round=i,pid=pid,session=session,ledger=ledger,service=samples,client=payload['resources'],
                    highest_paired_sum_kib=max(r['combined_kib'] for r in paired_valid),
                    maximum_sample_pss_kib=max(pss),memory_pressure_exit=killed)
        history.append(result)
        (folder/'audit.json').write_text(json.dumps(result,indent=2))
        if killed or any(min(a,b)>365762 for a,b in zip(pss,pss[1:])):
            raise ValueError('K1 resource stop condition')
        if len(history)==3:
            for field in ('fds','threads'):
                ends=[int(round_data['service'][-1][field]) for round_data in history]
                for_cycle=[abs(int(r['service'][-1][field])-int(r['service'][0][field])) for r in history]
                if ends[0]<ends[1]<ends[2] and ends[2]-ends[0]>max(for_cycle):
                    raise ValueError('post-close monotonic growth: '+field)
        if k==2:
            sums=[row['combined_kib'] for row in paired_valid]
            if (any(min(a,b)>199042 for a,b in zip(pss,pss[1:])) or
                any(min(a,b)>349603 for a,b in zip(sums,sums[1:]))):
                raise ValueError('K2 memory review required before fault test')
            runs=[e for e in events if e['state']=='REMOTE_RUN_START']
            ends={e['request']:e for e in events if e['state']=='REMOTE_RESULT'}
            if (len({r['remote_tid'] for r in runs})!=1 or ledger['max_physical']!=2 or
                any(ends[a['request']]['remote_ns']>b['remote_ns'] for a,b in zip(runs,runs[1:]))):
                raise ValueError('worker serialization or slot isolation')
        print('audited round',i,flush=True)
    if k==2:
        folder=out/'fault'
        folder.mkdir()
        shell('am','start','-W','-n',PACKAGE+'/.MainActivity')
        snapshot(folder,'before')
        try:
            instrument(folder,'twoSlotsTimeoutCancelAndMissingRelease')
        finally:
            raw=subprocess.run([adb,'-s',serial,'exec-out','run-as',PACKAGE,'cat','files/m5c-rgb-k2-fault.json'],capture_output=True)
            (folder/'fixture.json').write_bytes(raw.stdout)
            snapshot(folder,'after')
        events=json.loads(raw.stdout)
        result=audit(events,2)
        (folder/'audit.json').write_text(json.dumps(result,indent=2))
    return history


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--adb',required=True)
    p.add_argument('--serial',required=True)
    p.add_argument('output',type=Path)
    p.add_argument('--k',type=int,choices=(1,2),default=1)
    a=p.parse_args()
    run(a.adb,a.serial,a.output,a.k)
