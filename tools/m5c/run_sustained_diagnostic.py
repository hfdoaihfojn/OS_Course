"""Run ONLY after the operator confirms USB readiness. Use a fresh output directory."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import re
import zipfile
import time

PKG = "com.faceoslab.diagnostic"
RUNNER = PKG + ".test/androidx.test.runner.AndroidJUnitRunner"
SAMPLE = """echo BEGIN $(date +%s%3N); grep MemAvailable /proc/meminfo
for name in com.faceoslab.diagnostic com.faceoslab.diagnostic:ai; do
 p=$(pidof $name); if [ -n "$p" ]; then echo PROCESS $name $p
 run-as com.faceoslab.diagnostic grep '^Pss:' /proc/$p/smaps_rollup
 run-as com.faceoslab.diagnostic grep Threads /proc/$p/status
 run-as com.faceoslab.diagnostic ls /proc/$p/fd | wc -l
 fi; done; echo END $(date +%s%3N)"""
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("adb", "serial", "app", "test", "output"):
        parser.add_argument(arg)
    parser.add_argument("--combined-wall-ready", action="store_true",
                        help="operator confirmed unmanned wall; run camera producer with synthetic consumer")
    parser.add_argument("--sustained45",action="store_true",help="45-second combined profile with continuous log capture")
    a = parser.parse_args()
    if a.sustained45 and not a.combined_wall_ready:parser.error("combined wall confirmation required")
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    base = [a.adb, "-s", a.serial]
    def invoke(*args):
        reply = subprocess.run(base + list(args), capture_output=True, timeout=90)
        with (out/"commands.jsonl").open("a",encoding="utf8") as f:
            f.write(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                    args=args, code=reply.returncode))+"\n")
        if reply.returncode:
            (out/"command-error.bin").write_bytes(reply.stdout+reply.stderr)
            reply.check_returncode()
        return reply.stdout.decode(errors="replace").strip()
    def record(name,*args):
        result=invoke(*args)
        (out/name).write_text(result,encoding="utf8")
        return result
    # Only accept APKs with a known diagnostic package before installing any artifact.
    aapt=Path(a.adb).resolve().parents[1]/"build-tools/35.0.0/aapt.exe"
    root=Path(__file__).resolve().parents[2]
    prior=root/"docs/evidence/m4/runtime-integration-20261204"
    with zipfile.ZipFile(a.app) as z:
        native={name:hashlib.sha256(z.read("lib/arm64-v8a/"+name)).hexdigest()
                for name in ("libonnxruntime.so","libonnxruntime4j_jni.so")}
    versions=[]
    for version in ["1.20.0","1.25.1"]:
        libs=json.loads((prior/f"aar-{version}.json").read_bytes())["libraries"]
        if all(any(lib["name"]=="jni/arm64-v8a/"+name and lib["sha256"]==digest for lib in libs)
               for name,digest in native.items()):versions.append(version)
    if len(versions)!=1:raise ValueError("unverified ARM64 runtime pair")
    with zipfile.ZipFile(a.test) as z:
        rgb=hashlib.sha256(z.read("assets/m5c/pattern.rgb")).hexdigest()
    if rgb!="eb63f4737f6f80eab6b598f723ed2885e954af2449edf93ebb0bc6c60a6381a8":raise ValueError("wrong fixed RGB")
    (out/"binding.json").write_text(json.dumps(dict(runtime=versions[0],native=native,rgb=rgb),indent=2))
    if a.combined_wall_ready:
        if versions != ["1.25.1"]:raise ValueError("combined experiment requires candidate")
        lock=root/"docs/models/model-lock.json"
        models={m["id"]:m["converted_onnx_sha256"] for m in json.loads(lock.read_bytes())["models"]}
        with zipfile.ZipFile(a.app) as z:
            for model,path in {"scrfd_500m_kps":"m3/scrfd","minifas_v2":"m4/minifas_v2","edgeface_xxs":"m4/edgeface_xxs"}.items():
                if hashlib.sha256(z.read("assets/"+path+".onnx")).hexdigest()!=models[model]:
                    raise ValueError("model lock mismatch "+model)
        (out/"source.json").write_text(json.dumps(dict(head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            model_lock=hashlib.sha256(lock.read_bytes()).hexdigest(),source="wall camera; procedural 320x240 consumer"),indent=2))
    power=record("battery-start.txt","shell","dumpsys","battery")
    if "USB powered: true" not in power or "mWakefulness=Awake" not in invoke("shell","dumpsys","power"):
        raise RuntimeError("requires USB power and awake screen")
    for apk,pkg in [(a.app,PKG),(a.test,PKG+".test")]:
        badging=subprocess.check_output([str(aapt),"dump","badging",apk]).decode(errors="replace")
        if not badging.startswith("package: name='"+pkg+"'"):raise ValueError("unexpected package")
        sha=hashlib.sha256(Path(apk).read_bytes()).hexdigest()
        install=invoke("install","-r","-t",apk)
        if "Success" not in install:raise RuntimeError(install)
        path=invoke("shell","pm","path",pkg).removeprefix("package:")
        device_sha=invoke("shell","sha256sum",path).split()[0]
        (out/(pkg+".json")).write_text(json.dumps(dict(apk=apk,host_sha=sha,installed_sha=device_sha,
            path=path,package=pkg,updated=[s.strip() for s in invoke("shell","dumpsys","package",pkg).splitlines() if "lastUpdateTime=" in s or "pageSizeCompat=" in s])))
        if sha!=device_sha:raise ValueError("installed SHA mismatch")
    record("page.txt","shell","getconf","PAGE_SIZE")
    record("thermal-before.txt","shell","dumpsys","thermalservice")
    record("power-before.txt","shell","dumpsys","battery")
    record("exits-before.txt","shell","dumpsys","activity","exit-info",PKG)
    method="com.faceoslab.ipc.CameraIpcTest#"
    if a.combined_wall_ready:
        if "android.permission.CAMERA: granted=true" not in invoke("shell","dumpsys","package",PKG):
            raise ValueError("camera permission absent")
        launch=["shell","am","start","-W","-n",PKG+"/com.faceoslab.ipc.CameraDiagnosticActivity"]
        record("reference-foreground.txt",*launch)
    local=record("local.txt","shell","am","instrument","-w","-e","class",method+"localSynthetic",RUNNER)
    if "OK (1 test)" not in local:raise RuntimeError("local reference failed")
    invoke("shell","am","force-stop",PKG)
    def inventory():
        return set(invoke("shell","run-as",PKG,"ls","files").splitlines())
    old_files=inventory()
    t=invoke("shell","date","+%s")+".000"
    if a.combined_wall_ready:
        record("reference.json","shell","run-as",PKG,"cat","files/camera-synthetic-local.json")
        record("combined-foreground.txt",*launch)
    case="combinedWallAndPattern" if a.combined_wall_ready else "sustainedSingleWorker"
    extra=["-e","wallReady","yes"] if a.combined_wall_ready else []
    if a.sustained45:
        import uuid
        journal_id=str(uuid.uuid4())
        extra+=["-e","combinedProfile","sustained45","-e","journalId",journal_id]
    cmd=base+["shell","am","instrument","-w","-e","class",method+case,*extra,RUNNER]
    (out/"instrument-command.json").write_text(json.dumps(cmd[3:]))
    with (out/"instrument.txt").open("wb") as f:
        logger=None
        if a.sustained45:
            stream=(out/"events.txt").open("wb")
            logger=subprocess.Popen(base+["logcat","-T",t,"-v","threadtime","-s","FaceOSCameraIPC:I","FaceOSCameraMem:I","FaceOSRgb:I"],stdout=stream,stderr=subprocess.STDOUT)
        proc=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
        start=time.monotonic()
        try:
            with (out/"samples.txt").open("w",encoding="utf8") as samples:
                while proc.poll() is None:
                    samples.write(invoke("shell",SAMPLE)+"\n");samples.flush()
                    if time.monotonic()-start>240:raise TimeoutError("batch exceeded 240s")
                    time.sleep(.15)
        finally:
            if proc.poll() is None:
                invoke("shell","am","force-stop",PKG);proc.wait(timeout=15)
            record("stages.txt","logcat","-d","-T",t,"-v","epoch","-s","FaceOSRgb:I")
            if a.combined_wall_ready:
                if logger:
                    logger.terminate();logger.wait(timeout=10);stream.close()
                else:record("events.txt","logcat","-d","-T",t,"-v","threadtime","-s","FaceOSCameraIPC:I","FaceOSCameraMem:I","FaceOSRgb:I")
                (out/"instrument-exit.txt").write_text(str(proc.returncode))
            for name in sorted(inventory()-old_files):
                if re.fullmatch(r"sustained-[0-9a-f-]{36}\.jsonl",name):
                    record(name,"shell","run-as",PKG,"cat","files/"+name)
            record("exits-after.txt","shell","dumpsys","activity","exit-info",PKG)
            record("thermal-after.txt","shell","dumpsys","thermalservice")
            if a.sustained45:
                for name in ["events.jsonl","samples.jsonl","seal.json"]:
                    args=["exec-out","run-as",PKG,"cat","files/trial-"+journal_id+"/"+name]
                    r=subprocess.run(base+args,capture_output=True,timeout=45)
                    (out/name).write_bytes(r.stdout)
                    with (out/"commands.jsonl").open("a") as log:
                        print(json.dumps(dict(args=args,code=r.returncode)),file=log)
                    if r.returncode: (out/(name+".error")).write_bytes(r.stderr)
    if "OK (1 test)" not in (out/"instrument.txt").read_text(errors="replace"):
        raise RuntimeError("inspect failed batch before next run")
if __name__=="__main__":
    main()
