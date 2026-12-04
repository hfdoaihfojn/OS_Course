"""Offline audit. Run from any directory with the archived repository layout."""
import hashlib
import json
import re
from pathlib import Path
from summarize_sustained import summarize

ROOT = Path(__file__).resolve().parents[2]
M4 = ROOT / 'docs/evidence/m4'
RUN = M4 / 'upgrade-gate-redmi-20261204'
PKG = 'com.faceoslab.diagnostic'
def need(ok, reason):
    if not ok:
        raise ValueError(reason)
def read(path):
    return json.loads(path.read_bytes())
def audit(folder,version):
    d=RUN/folder
    binding=read(d/'binding.json')
    historical=read(M4/'upgrade-gate-offline-20261204/historical-binding.json')['rows']
    source={r['sha256'] for r in historical if r['version']==version and r['path'].endswith('app-cameraLab.apk')}
    expected=(source,{'4d711628bc58db1ab0789f0ef6930075d9afeaf587e8e9d7f1c7b15427e6f818'})
    commands=[json.loads(l) for l in (d/'commands.jsonl').read_text().splitlines() if l.strip()]
    for package,pins in zip((PKG,PKG+'.test'),expected):
        a=read(d/(package+'.json'))
        need(a['package']==package and a['host_sha']==a['installed_sha'] and a['host_sha'] in pins,'APK receipt')
        need(any(c['code']==0 and c['args']==['install','-r','-t',a['apk']] for c in commands),'install')
        need(any(c['code']==0 and c['args']==['shell','sha256sum',a['path']] for c in commands),'device hash')
    libs=read(M4/'runtime-integration-20261204'/('aar-'+version+'.json'))['libraries']
    need(binding['runtime']==version and binding['rgb']=='eb63f4737f6f80eab6b598f723ed2885e954af2449edf93ebb0bc6c60a6381a8','runtime/input')
    for n in ['libonnxruntime.so','libonnxruntime4j_jni.so']:
        need(any(l['name']=='jni/arm64-v8a/'+n and l['sha256']==binding['native'][n] for l in libs),'native pair')
    paths=list(d.glob('sustained-*.jsonl')); need(len(paths)==1,'trace count')
    rows=[json.loads(line) for line in paths[0].read_text().splitlines() if line.strip()]
    result=summarize(rows)
    stages=[dict(re.findall(r'(\w+)=(\S+)',line)) for line in (d/'stages.txt').read_text().splitlines() if 'stage=' in line]
    need([s['stage'] for s in stages]==['registered','models_loaded']+['run_finished']*24+['closed'],'stage sequence')
    need({int(s['pid']) for s in stages}=={result['pid']} and len({s['session'] for s in stages})==1,'session')
    for n in ['instrument.txt','local.txt']:need('OK (1 test)' in (d/n).read_text(),'instrumentation')
    exceeds=[r['frame'] for r in rows if r['pss_kib']>365762]
    pairs=[]
    for start,body,end in re.findall(r'BEGIN (\d+)(.*?)END (\d+)',(d/'samples.txt').read_text(),re.S):
        values={name:(int(pid),int(pss)) for name,pid,pss in re.findall(r'PROCESS (\S+) (\d+)\s+Pss:\s+(\d+)',body)}
        if set(values)=={PKG,PKG+':ai'} and values[PKG+':ai'][0]==result['pid']:
            need(int(end)>=int(start),'sampling time')
            pairs.append((sum(pss for _,pss in values.values()),int(end)-int(start)))
    need(pairs,'paired samples')
    exit_records=[r for r in re.split(r'ApplicationExitInfo #\d+:',(d/'exits-after.txt').read_text()) if re.search(r'pid='+str(result['pid'])+r'\b',r)]
    need(len(exit_records)==1 and 'process='+PKG+':ai reason=10' in exit_records[0] and 'FORCE STOP' in exit_records[0],'exit reason')
    return dict(trace=result,exceeded_frames=exceeds,closed_kib=int(stages[-1]['pss_kib']),fds=int(stages[-1]['fds']),
                threads=int(stages[-1]['threads']),peak_external_pair=max(pairs),page=int((d/'page.txt').read_text()))
if __name__=='__main__':
    print(json.dumps({v:audit(f,v) for f,v in [('old-awake','1.20.0'),('candidate','1.25.1')]},indent=2))
