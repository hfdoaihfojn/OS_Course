"""K90 E2: freeze first, install verified APKs, gate measurements on numerical tests."""
import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path
from e2_metrics import report
from run_formal_camera import ROOT, APP, TEST, PKG, require, sha, write

OUT=ROOT/"docs/evidence/m6/e2-k90-v1"
BASE=json.loads((ROOT/"docs/evidence/m6/e0-e6-fixed-v3/freeze.json").read_bytes())
ORDER=[("wall","local"),("wall","remote"),("combined","remote"),("combined","local"),
       ("wall","remote"),("wall","local"),("combined","local"),("combined","remote")]


def run(adb, *, out=OUT, order=ORDER, summarize=report, e5=False, e4=False, resume_export=False):
    def cmd(*args,save=None):
        p=subprocess.run([adb,*map(str,args)],capture_output=True,timeout=180)
        with (out/"commands.jsonl").open("a",encoding="utf8") as f:
            import time
            print(json.dumps(dict(args=list(map(str,args)),utc_ns=time.time_ns(),exit=p.returncode,stderr=p.stderr.decode(errors="replace"))),file=f)
        if save:save.write_bytes(p.stdout)
        p.check_returncode()
        return p.stdout
    def test(method,dest,*extra):
        raw=cmd("shell","am","instrument","-w","-e","class",method,*extra,PKG+".test/androidx.test.runner.AndroidJUnitRunner",save=dest)
        require(b"OK (1 test)" in raw,method)
    def inventory():
        return set(re.findall(r"(?m)^m6-[a-f0-9-]{36}$",cmd("shell","run-as",PKG,"ls","files").decode().replace("\r","")))
    lock=ROOT/"docs/models/model-lock.json"
    if resume_export:
        require(e4 and (out/"run-01/instrument.txt").read_bytes().count(b"OK (1 test)")==1 and
                not (out/"run-01/metrics.json").exists() and not (out/"run-02").exists(),"resume first export only")
    else:require(not (out/"freeze.json").exists(),"batch already frozen")
    require(cmd("shell","getconf","PAGE_SIZE").strip()==b"4096","page size")
    device={k:cmd("shell","getprop",k).decode().strip() for k in BASE["device"]}
    require(device==BASE["device"],"device binding")
    require(sha(lock.read_bytes())==BASE["model_lock"],"model lock")
    with zipfile.ZipFile(APP) as apk:
        native={k:sha(apk.read("lib/arm64-v8a/"+k)) for k in BASE["native"]}
        require(native==BASE["native"],"runtime")
        models={m["id"]:m["converted_onnx_sha256"] for m in json.loads(lock.read_bytes())["models"]}
        for m,f in {"scrfd_500m_kps":"m3/scrfd","edgeface_xxs":"m4/edgeface_xxs","minifas_v2":"m4/minifas_v2"}.items():
            require(sha(apk.read("assets/"+f+".onnx"))==models[m],"model "+m)
        pattern=sha(apk.read("assets/m6/pattern.rgb"))
    cfg=dict(device=device,page_size=4096,rotation=0,order=order,git=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),apk=sha(APP.read_bytes()),test_apk=sha(TEST.read_bytes()),model_lock=BASE["model_lock"],native=native,runtime="1.20.0",pattern=pattern,protocol=sha((out/"protocol.md").read_bytes()))
    if e4:cfg["trace_config"]=sha(Path(__file__).with_name("request.pbtxt").read_bytes())
    if resume_export:
        frozen=json.loads((out/"freeze.json").read_bytes())
        require(all(frozen[k]==json.loads(json.dumps(v)) for k,v in cfg.items() if k!="git"),"resume frozen configuration")
    else:write(out/"freeze.json",cfg)
    for f,pkg,key in [(APP,PKG,"apk"),(TEST,PKG+".test","test_apk")]:
        if not resume_export:require(b"Success" in cmd("install","-r","-t",f),"install")
        path=cmd("shell","pm","path",pkg).decode().strip().removeprefix("package:")
        require(cmd("shell","sha256sum",path).decode().split()[0]==cfg[key],"installed hash")
    cls="com.faceoslab.ipc.CameraIpcTest#"
    if not resume_export:
        test("com.faceoslab.FixedInputModelTest#fixedInputCorrectnessAndLifecycle",out/"m2-test.txt")
        cmd("exec-out","run-as",PKG,"cat","files/m2-results/android-report.json",save=out/"m2.json")
        test(cls+"localSynthetic",out/"local-preflight.txt")
        cmd("exec-out","run-as",PKG,"cat","files/camera-synthetic-local.json",save=out/"reference.json")
        if e5:
            for capacity,policy_name in [(1,"old"),(2,"old"),(2,"new")]:
                test(cls+"remoteSyntheticAndInflightStop",out/f"preflight-{capacity}-{policy_name}.txt","-e","queue",str(capacity),"-e","policy",policy_name)
                cmd("exec-out","run-as",PKG,"cat","files/camera-synthetic-events.json",save=out/f"preflight-{capacity}-{policy_name}.json")
        else:
            test(cls+"remoteSyntheticAndInflightStop",out/"remote-preflight.txt")
        cmd("exec-out","run-as",PKG,"cat","files/camera-synthetic-events.json",save=out/"preflight-events.json")
    for index,condition in enumerate(order,1):
        source,execution,*policy=condition
        if e4:
            intra,tracking=policy
            policy=[]
        options=dict(queue=policy[0],policy=policy[1]) if policy else {}
        flags=["-e","queue",str(policy[0]),"-e","policy",policy[1]] if policy else []
        if e4:
            options.update(intra=intra,tracking=tracking)
            flags.extend(["-e","e4_intra",str(intra)])
        d=out/f"run-{index:02}"
        if not (resume_export and index==1):
            d.mkdir()
            write(d/"condition.json",dict(**options,source=source,execution=execution,mode="regular",rotation=0,freeze=sha((out/"freeze.json").read_bytes())))
            before=inventory()
            cmd("shell","dumpsys","battery",save=d/"battery.txt")
            cmd("shell","dumpsys","activity","exit-info",PKG,save=d/"exit-before.txt")
            if e4 and tracking:
                from run_e4 import start_trace,save_trace
                trace=start_trace(cmd,d)
            try:
                test(cls+"formalCameraWindow",d/"instrument.txt","-e","wallReady","yes","-e","rotation","0","-e","source",source,"-e","mode","regular","-e","execution",execution,*flags)
            finally:
                if e4 and tracking:save_trace(cmd,d,trace)
                dirs=inventory()-before
                if len(dirs)==1:
                    folder=dirs.pop()
                    for name in ["events.jsonl","samples.jsonl","seal.json"]:
                        cmd("exec-out","run-as",PKG,"cat","files/"+folder+"/"+name,save=d/name)
                cmd("shell","dumpsys","activity","exit-info",PKG,save=d/"exit-after.txt")
        if e4:
            session=json.loads((d/"events.jsonl").read_bytes().splitlines()[0])["session"]
            for file,name in [(f"e4-resources-{session}.jsonl","resources.jsonl"),(f"e4-post-{session}.json","post.json")]:
                cmd("exec-out","run-as",PKG,"cat","files/"+file,save=d/name)
        data=summarize(d)
        events=[json.loads(line) for line in (d/"events.jsonl").read_bytes().splitlines()]
        pids={r[k] for r in events for k in ("pid","remote_pid") if r.get(k)}
        for entry in re.split(r"ApplicationExitInfo #\d+:",(d/"exit-after.txt").read_text(errors="replace"))[1:]:
            match=re.search(r"\bpid=(\d+)",entry)
            if match and int(match[1]) in pids:require("FORCE STOP" in entry and "reason=10" in entry,"process exit")
        write(d/"metrics.json",data)
        print(d.name,source,execution,len(data["ui_ids"]),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb");p.add_argument("--wall-ready",action="store_true",required=True)
    run(p.parse_args().adb)
