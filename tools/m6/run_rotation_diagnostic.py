"""Short metadata-only cold starts, retaining each attempt before checking its outcome."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

method=sys.argv[3] if len(sys.argv)>3 else "coldRotationTimeline"
if method not in ("coldRotationTimeline","fixedRotationTimeline"):
    raise ValueError("metadata test only")
adb=sys.argv[1]
dst=Path(sys.argv[2])
dst.mkdir(exist_ok=False)
pkg="com.faceoslab.diagnostic"

def cmd(*args):
    r=subprocess.run([adb,*map(str,args)],capture_output=True,timeout=120)
    with (dst/"commands.jsonl").open("a",encoding="utf8") as out:
        print(json.dumps(dict(args=list(map(str,args)),exit=r.returncode,utc_ns=time.time_ns(),stderr=r.stderr.decode(errors="replace"))),file=out)
    r.check_returncode()
    return r.stdout

def dirs():
    return {s for s in cmd("shell","run-as",pkg,"ls","files").decode().split() if s.startswith("rotation-")}

bindings={}
for f,app in [(Path("app/build/outputs/apk/cameraLab/app-cameraLab.apk"),pkg),(Path("app/build/outputs/apk/androidTest/cameraLab/app-cameraLab-androidTest.apk"),pkg+".test")]:
    if b"Success" not in cmd("install","-r","-t",f):
        raise ValueError("install")
    device_path=cmd("shell","pm","path",app).decode().strip().removeprefix("package:")
    h=hashlib.sha256(f.read_bytes()).hexdigest()
    if cmd("shell","sha256sum",device_path).decode().split()[0]!=h:
        raise ValueError("installed SHA")
    bindings[app]=h
(dst/"bindings.json").write_text(json.dumps(bindings,indent=2))
for number,n in enumerate((2,1),1):
    before=dirs()
    log=cmd("shell","am","instrument","-w","-e","class","com.faceoslab.ipc.CameraIpcTest#"+method,"-e","wallReady","yes","-e","bindings",str(n),pkg+".test/androidx.test.runner.AndroidJUnitRunner")
    (dst/f"instrument-{number}.txt").write_bytes(log)
    for name in sorted(dirs()-before):
        (dst/f"timeline-{number}-{name}.json").write_bytes(cmd("exec-out","run-as",pkg,"cat","files/"+name+"/timeline.json"))
    if b"OK (1 test)" not in log:
        raise ValueError(f"short diagnostic {number}")
