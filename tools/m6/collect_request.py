"""One synthetic diagnostic instrumentation, no camera. Keep full system trace locally."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import uuid

def collect(adb,out,private):
    out.mkdir(parents=True,exist_ok=False)
    private.mkdir(parents=True,exist_ok=False)
    pkg="com.faceoslab.diagnostic"
    def run(args,save=None,check=True):
        p=subprocess.run([adb,*args],capture_output=True,timeout=90)
        with (out/"commands.jsonl").open("a",encoding="utf8") as log:
            print(json.dumps(dict(args=args,code=p.returncode,stderr=p.stderr.decode(errors="replace"),utc_ns=time.time_ns())),file=log)
        if save:save.write_bytes(p.stdout)
        if check:p.check_returncode()
        return p.stdout
    def inventory():
        return {
            n for n in run(["shell","run-as",pkg,"ls","files"]).decode().splitlines() if re.fullmatch(r"m6-[a-f0-9-]{36}",n)}
    tag="m6-"+uuid.uuid4().hex
    cfg="/data/misc/perfetto-configs/"+tag+".pbtxt"
    remote="/data/misc/perfetto-traces/"+tag+".pftrace"
    run(["shell","getconf","PAGE_SIZE"],out/"page.txt")
    run(["shell","getprop","ro.product.cpu.abi"],out/"abi.txt")
    for pack,name in [(pkg,"app-cameraLab.apk"),(pkg+".test","app-cameraLab-androidTest.apk")]:
        f=next(Path("app/build/outputs/apk").rglob(name))
        run(["install","-r","-t",str(f)],out/(pack+"-install.txt"))
        installed=run(["shell","pm","path",pack]).decode().strip().removeprefix("package:")
        actual=run(["shell","sha256sum",installed]).decode().split()[0]
        if actual!=hashlib.sha256(f.read_bytes()).hexdigest():raise ValueError("APK mismatch")
        (out/(pack+"-sha.txt")).write_text(actual)
    old=inventory()
    run(["push",str(Path(__file__).with_name("request.pbtxt")),cfg])
    try:
        run(["shell","perfetto","--background-wait","--txt","-c",cfg,"-o",remote],out/"perfetto-start.txt")
        start=time.monotonic()
        instrument=run(["shell","am","instrument","-w","-e","class","com.faceoslab.ipc.CameraIpcTest#measuredSyntheticPage",pkg+".test/androidx.test.runner.AndroidJUnitRunner"],out/"instrument.txt")
        time.sleep(max(0,21-(time.monotonic()-start)))
        run(["exec-out","cat",remote],private/"request.pftrace")
        added=inventory()-old
        if len(added)!=1:raise ValueError("journal count")
        folder=added.pop()
        for n in ["seal.json","events.jsonl","samples.jsonl","panel.txt"]:
            run(["exec-out","run-as",pkg,"cat","files/"+folder+"/"+n],out/n,check=n!="panel.txt")
        if b"OK (1 test)" not in instrument:raise ValueError("instrumentation failed")
    finally:run(["shell","rm","-f",cfg,remote])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb")
    p.add_argument("out",type=Path)
    p.add_argument("private",type=Path)
    a=p.parse_args()
    collect(a.adb,a.out,a.private)
