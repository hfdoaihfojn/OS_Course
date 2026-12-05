"""Fixed synthetic E4 admission probe. Never starts CameraX or a performance window."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import zipfile

from run_formal_camera import APP, TEST, PKG, ROOT, require, sha, write
from window_metrics import rows
from audit_device import audit

BASE = ROOT/"docs/evidence/m6/e5-k90-v1"
OUT = ROOT/"docs/evidence/m6/e4-intra-preflight"


def inspect_arm(d, intra):
    report=json.loads((d/"m2.json").read_bytes())
    require(report["all_pass"] and report["intra"]==intra and report["ort"]=="1.20.0","M2 gate")
    outputs=[o for m in report["models"] for c in m["cases"] for o in c["outputs"]]
    require(len(outputs)==38 and all(o["pass"] and o["violations"]==0 for o in outputs),"M2 outputs")
    events=json.loads((d/"events.json").read_bytes())
    ownership=audit(events,1)
    ref=json.loads((BASE/"reference.json").read_bytes())
    outcomes=[e for e in events if e["state"]=="REMOTE_RESULT"]
    require(len(outcomes)==2 and len(ref)==12,"expected two serial synthetic frames")
    diffs=[]
    spans=[]
    for result in outcomes:
        rid=result["request"]
        actual=json.loads(result["digest"])
        require(set(actual)==set(ref),"output names")
        diffs.append(sorted(k for k in ref if ref[k]!=actual[k]))
        g={e["state"]:e for e in events if e.get("request")==rid}
        phases=json.loads(g["REMOTE_STAGES"]["digest"])
        runs=[(a,b,k) for k,(a,b) in phases.items() if k.startswith("ort_")]
        require({k for _,_,k in runs}=={"ort_scrfd_500m_kps","ort_minifas_v2","ort_edgeface_xxs"} and all(g["REMOTE_RUN_START"]["remote_ns"]<=a<b<=result["remote_ns"] for a,b,k in runs),"model timing")
        spans.extend(dict(begin=a,end=b,model=k,request=rid,tid=result["remote_tid"]) for a,b,k in runs)
    spans.sort(key=lambda x:x["begin"])
    require(all(a["end"]<=b["begin"] for a,b in zip(spans,spans[1:])) and len({p["tid"] for p in spans})==1,"overlap or extra worker")
    snapshots=rows(d/"resources.jsonl")
    require([r["stage"] for r in snapshots]==["registered","models_loaded","run_finished","run_finished","closed"],"resource lifecycle")
    require(all(r["session"]==events[0]["session"] and r["pid"]==outcomes[0]["remote_pid"] and r["intra"]==intra and r["inter"]==1 for r in snapshots),"resource binding")
    require(all(r["pss_kib"]>0 and r["fds"]>0 for r in snapshots),"resource values")
    return dict(intra=intra,m2_outputs=len(outputs),max_abs_vs_reference=max(o["max_abs"] for o in outputs),
                differing_keys=diffs,ownership=ownership,runs=spans,resources=[dict(stage=r["stage"],pss_kib=r["pss_kib"],fds=r["fds"],threads=len(r["tasks"]),native_bytes=r["native_bytes"]) for r in snapshots])


def run(adb):
    def cmd(args,dest=None):
        p=subprocess.run([adb,*map(str,args)],capture_output=True,timeout=180)
        with (OUT/"commands.jsonl").open("a",encoding="utf8") as f:
            print(json.dumps(dict(args=list(map(str,args)),exit=p.returncode,utc_ns=time.time_ns(),stderr=p.stderr.decode(errors="replace"))),file=f)
        if dest:dest.write_bytes(p.stdout)
        p.check_returncode()
        return p.stdout
    def fetch(path,dest):
        cmd(["exec-out","run-as",PKG,"cat","files/"+path],dest)
    def test(method,i,dest):
        return cmd(["shell","am","instrument","-w","-e","class",method,"-e","e4_intra",str(i),PKG+".test/androidx.test.runner.AndroidJUnitRunner"],dest)
    base=json.loads((BASE/"freeze.json").read_bytes())
    require(not (OUT/"manifest.json").exists(),"existing batch")
    require(cmd(["shell","getconf","PAGE_SIZE"]).strip()==b"4096","page size")
    device={k:cmd(["shell","getprop",k]).decode().strip() for k in base["device"]}
    require(device==base["device"],"device")
    lock=ROOT/"docs/models/model-lock.json"
    require(sha(lock.read_bytes())==base["model_lock"],"model lock")
    with zipfile.ZipFile(APP) as z:
        for name,h in base["native"].items():require(sha(z.read("lib/arm64-v8a/"+name))==h,"runtime")
        models={m["id"]:m["converted_onnx_sha256"] for m in json.loads(lock.read_bytes())["models"]}
        for k,f in {"scrfd_500m_kps":"m3/scrfd","edgeface_xxs":"m4/edgeface_xxs","minifas_v2":"m4/minifas_v2"}.items():
            require(sha(z.read("assets/"+f+".onnx"))==models[k],"model content")
    with zipfile.ZipFile(TEST) as z:require(sha(z.read("assets/m5c/pattern.rgb"))==base["pattern"],"fixture")
    cfg=dict(device=device,page_size=4096,code=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
             apk=sha(APP.read_bytes()),test_apk=sha(TEST.read_bytes()),native=base["native"],model_lock=base["model_lock"],pattern=base["pattern"],
             order=[1,2],inter=1,k=1,outer_workers=1,frames_per_arm=2,reference_sha=sha((BASE/"reference.json").read_bytes()))
    write(OUT/"manifest.json",cfg)
    for apk,pkg,h in [(APP,PKG,cfg["apk"]),(TEST,PKG+".test",cfg["test_apk"])]:
        require(b"Success" in cmd(["install","-r","-t",apk]),"install")
        path=cmd(["shell","pm","path",pkg]).decode().strip().removeprefix("package:")
        require(cmd(["shell","sha256sum",path]).decode().split()[0]==h,"installed hash")
    for i in cfg["order"]:
        d=OUT/f"intra-{i}";d.mkdir()
        m=test("com.faceoslab.FixedInputModelTest#fixedInputCorrectnessAndLifecycle",i,d/"m2-test.txt")
        fetch("m2-results/android-report.json",d/"m2.json")
        require(b"OK (1 test)" in m,"M2 failed; stop")
        log=test("com.faceoslab.ipc.CameraIpcTest#e4SerialPreflight",i,d/"remote-test.txt")
        fetch(f"e4-arm-{i}.json",d/"events.json")
        events=json.loads((d/"events.json").read_bytes())
        fetch("e4-resources-"+events[0]["session"]+".jsonl",d/"resources.jsonl")
        pid=str(next(e["remote_pid"] for e in events if e["state"]=="REMOTE_READY"))
        time.sleep(2)
        # Record absence explicitly if Android has already removed the service process.
        shell=f'if [ -d /proc/{pid} ]; then cat /proc/{pid}/stat; ls /proc/{pid}/fd | wc -l; ls /proc/{pid}/task; else echo PROCESS_GONE; fi'
        cmd(["shell","run-as",PKG,"sh","-c","'"+shell+"'"],d/"after-unbind-proc.txt")
        cmd(["shell","dumpsys","meminfo",pid],d/"after-unbind-meminfo.txt")
        cmd(["shell","dumpsys","activity","exit-info",PKG],d/"exit-info.txt")
        require(b"OK (1 test)" in log,"remote test")
        result=inspect_arm(d,i)
        write(d/"audit.json",result)
        print(i,result["differing_keys"],result["resources"],flush=True)
        require(not any(result["differing_keys"]),"synthetic digest mismatch; retain evidence and pause")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("adb");run(p.parse_args().adb)
