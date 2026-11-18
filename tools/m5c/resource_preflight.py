"""Repeat the approved Redmi K=1 fixture; archive failures before evaluating the gate."""
import argparse
import hashlib
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from audit_device import audit

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'com.faceoslab'
RUNNER = PACKAGE + '.test/androidx.test.runner.AndroidJUnitRunner'


def run(adb, serial, out):
    out.mkdir(parents=True, exist_ok=False)
    def command(*args, timeout=30):
        return subprocess.check_output([adb, '-s', serial, *args], timeout=timeout)
    def shell(*args):
        return command('shell', *args)

    approved = json.loads((ROOT/'docs/evidence/m5c/device-20261118-113353/manifest.json').read_bytes())
    config = {'runner_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'tested_source':approved['git_head'], 'apks':{}, 'device':shell('getprop','ro.build.fingerprint').decode().strip()}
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
    for i in range(1,4):
        folder = out/f'round-{i}'
        folder.mkdir()
        snapshot(folder,'before')
        battery=(folder/'battery-before.txt').read_text()
        if not re.search(r'(USB|AC) powered: true',battery):
            raise ValueError('external power unavailable')
        finished = threading.Event()
        def paired():
            with (folder/'paired-meminfo.txt').open('wb') as stream:
                while not finished.is_set():
                    start=time.monotonic_ns()
                    data=shell('dumpsys','meminfo','--package',PACKAGE)
                    stream.write(f'\nHOST_NS {start} {time.monotonic_ns()}\n'.encode()+data)
                    finished.wait(.35)
        thread=threading.Thread(target=paired)
        thread.start()
        try:
            instrument(folder,'compareNamedOutputsAcrossProcessesAndM2Reference')
        finally:
            finished.set()
            thread.join()
            snapshot(folder,'after')
            (folder/'service-log.txt').write_bytes(command('logcat','-d','-v','threadtime','-s','FaceOSRgb:I','FaceOSPool:I','*:S'))
            raw=subprocess.run([adb,'-s',serial,'exec-out','run-as',PACKAGE,'cat','files/m5c-rgb-k1.json'],capture_output=True)
            (folder/'fixture.json').write_bytes(raw.stdout)
        payload=json.loads(raw.stdout)
        events=payload['events']
        ledger=audit(events,1)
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
        exits=(folder/'exits-after.txt').read_text()
        killed=any(re.search(r'\bpid='+str(pid)+r'\b',item) and 'normal_mem_pressure' in item
                   for item in exits.split('ApplicationExitInfo #'))
        result=dict(round=i,pid=pid,session=session,ledger=ledger,service=samples,client=payload['resources'],
                    maximum_sample_pss_kib=max(pss),memory_pressure_exit=killed)
        history.append(result)
        (folder/'audit.json').write_text(json.dumps(result,indent=2))
        if killed or any(min(a,b)>365762 for a,b in zip(pss,pss[1:])):
            raise ValueError('K1 resource stop condition')
        print('audited round',i,flush=True)
    return history


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--adb',required=True)
    p.add_argument('--serial',required=True)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    run(a.adb,a.serial,a.output)
