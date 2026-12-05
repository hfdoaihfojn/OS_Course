"""Run only the non-formal camera configuration probe, preserving stop evidence."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from audit_wall_preflight import audit_fixed_wall,need

ROOT=Path(__file__).resolve().parents[2]
PKG="com.faceoslab.diagnostic"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("adb")
    p.add_argument("out",type=Path)
    p.add_argument("--wall-ready",action="store_true",required=True)
    a=p.parse_args()
    d=a.out
    d.mkdir(exist_ok=False)
    def cmd(*args):
        r=subprocess.run([a.adb,*map(str,args)],capture_output=True,timeout=180)
        with (d/"commands.jsonl").open("a",encoding="utf8") as f:
            print(json.dumps(dict(args=list(map(str,args)),exit=r.returncode,stderr=r.stderr.decode(errors="replace"))),file=f)
        r.check_returncode()
        return r.stdout
    def inventory():
        return set(re.findall(r"(?m)^preflight-[0-9a-f-]{36}$",cmd("shell","run-as",PKG,"ls","files").decode().replace("\r","")))
    cfg=json.loads((ROOT/"docs/evidence/m6/e0-e6/freeze.json").read_bytes())
    import zipfile
    base=ROOT/"app/build/outputs/apk"
    apk=base/"cameraLab/app-cameraLab.apk"
    with zipfile.ZipFile(apk) as z:
        for name,digest in cfg["native"].items():
            need(hashlib.sha256(z.read("lib/arm64-v8a/"+name)).hexdigest()==digest,"runtime")
        lock=ROOT/"docs/models/model-lock.json"
        need(hashlib.sha256(lock.read_bytes()).hexdigest()==cfg["model_lock"],"model lock")
        models={m["id"]:m["converted_onnx_sha256"] for m in json.loads(lock.read_bytes())["models"]}
        for model,path in {"scrfd_500m_kps":"m3/scrfd","edgeface_xxs":"m4/edgeface_xxs","minifas_v2":"m4/minifas_v2"}.items():
            need(hashlib.sha256(z.read("assets/"+path+".onnx")).hexdigest()==models[model],"model")
    device={k:cmd("shell","getprop",k).decode().strip() for k in cfg["device"]}
    need(device==cfg["device"] and cmd("shell","getconf","PAGE_SIZE").strip()==b"4096","device")
    installed={}
    for f,pkg in [(apk,PKG),(base/"androidTest/cameraLab/app-cameraLab-androidTest.apk",PKG+".test")]:
        need(b"Success" in cmd("install","-r","-t",f),"install")
        path=cmd("shell","pm","path",pkg).decode().strip().removeprefix("package:")
        h=hashlib.sha256(f.read_bytes()).hexdigest()
        need(cmd("shell","sha256sum",path).decode().split()[0]==h,"installed APK")
        installed[pkg]=h
    (d/"bindings.json").write_text(json.dumps(dict(device=device,page_size=4096,installed=installed,native=cfg["native"],model_lock=cfg["model_lock"],git=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()),indent=2))
    before=inventory()
    try:
        log=cmd("shell","am","instrument","-w","-e","class","com.faceoslab.ipc.CameraIpcTest#wallConfigurationPreflight","-e","wallReady","yes",PKG+".test/androidx.test.runner.AndroidJUnitRunner")
        (d/"instrument.txt").write_bytes(log)
    finally:
        dirs=[]
        for name in sorted(inventory()-before):
            sub=d/name
            sub.mkdir()
            for file in ["events.jsonl","samples.jsonl","seal.json"]:
                (sub/file).write_bytes(cmd("exec-out","run-as",PKG,"cat","files/"+name+"/"+file))
            dirs.append(sub)
    need(b"OK (1 test)" in log,"instrumentation stopped")
    reports=[audit_fixed_wall(sub) for sub in dirs]
    need(len(reports)==2 and reports[0]["session"]!=reports[1]["session"] and reports[0]["config"]==reports[1]["config"],"restart stability")
    need(all(r["config"][:7]==[640,480,0,0,0,640,480] for r in reports),"fixed camera geometry")
    (d/"audit.json").write_text(json.dumps(reports,indent=2))
    print(json.dumps(reports))

if __name__=="__main__":
    main()
