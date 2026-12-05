"""Freeze a camera batch and execute its trials in order when authorized."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import uuid
import zipfile
from audit_request import analyze

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"docs/evidence/m6/e0-e6-fixed-v3"
PKG="com.faceoslab.diagnostic"
ORDER=[("wall","regular"),("combined","regular"),("wall","regular"),("combined","regular"),("wall","monitor"),("wall","trace")]
APP=ROOT/"app/build/outputs/apk/cameraLab/app-cameraLab.apk"
TEST=ROOT/"app/build/outputs/apk/androidTest/cameraLab/app-cameraLab-androidTest.apk"
def sha(data):return hashlib.sha256(data).hexdigest()
def write(p,data):p.write_bytes(json.dumps(data,indent=2).encode())
def require(ok,reason):
    if not ok:raise ValueError(reason)
def adb(args,log,save=None):
    p=subprocess.run([ADB,*args],capture_output=True,timeout=180)
    with log.open("a",encoding="utf8") as f:print(json.dumps(dict(args=args,exit=p.returncode,utc_ns=time.time_ns(),stderr=p.stderr.decode(errors="replace"))),file=f)
    if save:save.write_bytes(p.stdout)
    p.check_returncode()
    return p.stdout
def freeze(rotation):
    require(rotation in (0,90,180,270),"declare batch rotation before freezing")
    require(not (OUT/"freeze.json").exists(),"already frozen")
    log=OUT/"freeze-commands.jsonl"
    def prop(name):return adb(["shell","getprop",name],log).decode().strip()
    page=adb(["shell","getconf","PAGE_SIZE"],log).decode().strip()
    device={k:prop(k) for k in ["ro.product.model","ro.product.cpu.abi","ro.build.version.release","ro.build.fingerprint"]}
    require(page=="4096" and device["ro.product.cpu.abi"]=="arm64-v8a","device")
    model_file=ROOT/"docs/models/model-lock.json"
    models={m["id"]:m["converted_onnx_sha256"] for m in json.loads(model_file.read_bytes())["models"]}
    libs=json.loads((ROOT/"docs/evidence/m4/runtime-integration-20261204/aar-1.20.0.json").read_bytes())["libraries"]
    with zipfile.ZipFile(APP) as z:
        native={n:sha(z.read("lib/arm64-v8a/"+n)) for n in ["libonnxruntime.so","libonnxruntime4j_jni.so"]}
        require(all(any(l["name"]=="jni/arm64-v8a/"+n and l["sha256"]==h for l in libs) for n,h in native.items()),"runtime AAR binding")
        for m,f in {"scrfd_500m_kps":"m3/scrfd","edgeface_xxs":"m4/edgeface_xxs","minifas_v2":"m4/minifas_v2"}.items():
            require(sha(z.read("assets/"+f+".onnx"))==models[m],"model lock")
    manifest=dict(code=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),device=device,page_size=int(page),runtime="1.20.0",
                  rotation=rotation,native=native,model_lock=sha(model_file.read_bytes()),apk=sha(APP.read_bytes()),test_apk=sha(TEST.read_bytes()),order=ORDER,
                  protocol=sha((OUT/"protocol.md").read_bytes()),trace_config=sha(Path(__file__).with_name("request.pbtxt").read_bytes()))
    manifest["preflight"] = preflight_binding(manifest)
    require(not (OUT/"freeze.json").exists(),"freeze already exists")
    write(OUT/"freeze.json",manifest)
def preflight_binding(cfg):
    from run_wall_preflight import audit_fixed_wall
    directory = OUT / "preflight"
    binding = json.loads((directory / "bindings.json").read_bytes())
    require(binding["installed"] == {PKG: cfg["apk"], PKG+".test": cfg["test_apk"]}
            and binding["device"] == cfg["device"] and binding["model_lock"] == cfg["model_lock"]
            and binding["native"] == cfg["native"] and binding["page_size"] == cfg["page_size"], "preflight build/device")
    seals = sorted(directory.glob("preflight-*/seal.json"))
    reports = [audit_fixed_wall(p.parent) for p in seals]
    require(len(reports) == 2 and reports[0]["session"] != reports[1]["session"]
            and json.loads(json.dumps(reports)) == json.loads((directory / "audit.json").read_bytes())
            and reports[0]["config"] == reports[1]["config"]
            and cfg["rotation"] == 0 and reports[0]["config"][:7] == [640,480,0,0,0,640,480], "preflight sessions")
    return {str(p.relative_to(directory).as_posix()): sha(p.read_bytes())
            for p in [directory / "audit.json", directory / "bindings.json", *seals]}

def execute():
    cfg=json.loads((OUT/"freeze.json").read_bytes())
    require(cfg["apk"]==sha(APP.read_bytes()) and cfg["test_apk"]==sha(TEST.read_bytes()) and cfg["protocol"]==sha((OUT/"protocol.md").read_bytes()) and cfg["order"]==list(map(list,ORDER)),"frozen inputs")
    require(preflight_binding(cfg) == cfg["preflight"], "preflight SHA")
    require(not (OUT/"run-commands.jsonl").exists(),"batch already started")
    log=OUT/"run-commands.jsonl"
    def cmd(args,save=None):return adb(args,log,save)
    def instrument(name,folder,extra=()):
        raw=cmd(["shell","am","instrument","-w","-e","class",name,*extra,PKG+".test/androidx.test.runner.AndroidJUnitRunner"],folder)
        require(b"OK (1 test)" in raw,name)
    for f,pkg,expected in [(APP,PKG,cfg["apk"]),(TEST,PKG+".test",cfg["test_apk"])]:
        cmd(["install","-r","-t",str(f)],OUT/(pkg+"-install.txt"))
        path=cmd(["shell","pm","path",pkg]).decode().strip().removeprefix("package:")
        require(cmd(["shell","sha256sum",path]).decode().split()[0]==expected,"installed SHA")
    instrument("com.faceoslab.FixedInputModelTest#fixedInputCorrectnessAndLifecycle",OUT/"m2.txt")
    cmd(["exec-out","run-as",PKG,"cat","files/m2-results/android-report.json"],OUT/"m2.json")
    instrument("com.faceoslab.ipc.CameraIpcTest#localSynthetic",OUT/"reference-test.txt")
    cmd(["exec-out","run-as",PKG,"cat","files/camera-synthetic-local.json"],OUT/"reference.json")
    def inventory():return set(re.findall(r"(?m)^m6-[a-f0-9-]{36}$",cmd(["shell","run-as",PKG,"ls","files"]).decode().replace("\r","")))
    for i,(source,mode) in enumerate(ORDER,1):
        d=OUT/f"run-{i:02}";d.mkdir()
        write(d/"condition.json",dict(source=source,mode=mode,rotation=cfg["rotation"],freeze=sha((OUT/"freeze.json").read_bytes())))
        before=inventory()
        cmd(["shell","dumpsys","activity","exit-info",PKG],d/"exit-before.txt")
        cmd(["shell","dumpsys","battery"],d/"battery.txt")
        tag="faceos-"+uuid.uuid4().hex
        conf="/data/misc/perfetto-configs/"+tag+".pbtxt"
        tr="/data/misc/perfetto-traces/"+tag+".pftrace"
        trace=mode=="trace"
        if trace:
            cmd(["push",str(Path(__file__).with_name("request.pbtxt")),conf])
            cmd(["shell","perfetto","--background-wait","--txt","-c",conf,"-o",tr])
        begin=time.monotonic()
        try:
            instrument("com.faceoslab.ipc.CameraIpcTest#formalCameraWindow",d/"instrument.txt",["-e","wallReady","yes","-e","mode",mode,"-e","source",source,"-e","rotation",str(cfg["rotation"])])
        finally:
            if trace:
                time.sleep(max(0,21-(time.monotonic()-begin)))
                private=ROOT/".local/m6-e6-raw";private.mkdir(exist_ok=True)
                cmd(["exec-out","cat",tr],private/(tag+".pftrace"))
                write(d/"trace-source.json",dict(file=tag+".pftrace",sha=sha((private/(tag+".pftrace")).read_bytes())))
                cmd(["shell","rm","-f",tr,conf])
            after=inventory()-before
            if len(after)==1:
                directory=after.pop()
                for name in ["seal.json","events.jsonl","samples.jsonl"]:
                    cmd(["exec-out","run-as",PKG,"cat","files/"+directory+"/"+name],d/name)
            cmd(["shell","dumpsys","activity","exit-info",PKG],d/"exit-after.txt")
        report=analyze(d,True)
        exit_text=(d/"exit-after.txt").read_text(errors="replace")
        target_pids={r["pid"] for r in map(json.loads,(d/"events.jsonl").read_bytes().splitlines()) if r.get("pid")}
        target_pids.update(r["remote_pid"] for r in map(json.loads,(d/"events.jsonl").read_bytes().splitlines()) if r.get("remote_pid"))
        for entry in re.split(r"ApplicationExitInfo #\d+:",exit_text)[1:]:
            pid=re.search(r"\bpid=(\d+)",entry)
            if pid and int(pid[1]) in target_pids:
                require("FORCE STOP" in entry and "reason=10" in entry,"process exit")
        write(d/"metrics.json",report)
        print(d.name,"PASS",len(report["cohort_ids"]),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["freeze","execute"])
    p.add_argument("adb")
    p.add_argument("--rotation",type=int,choices=(0,90,180,270))
    a=p.parse_args();ADB=a.adb
    if a.action=="freeze":freeze(a.rotation)
    else:execute()
