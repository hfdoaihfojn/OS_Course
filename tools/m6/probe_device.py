"""Short system-only probe. Raw traces stay in the supplied local directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

def probe(adb, folder):
    folder.mkdir(parents=True, exist_ok=False)
    records = []
    def run(args, name):
        p = subprocess.run([adb, *args], capture_output=True, timeout=45)
        output = folder / name
        output.write_bytes(p.stdout)
        records.append(dict(command=args, code=p.returncode, file=name,
                            sha256=hashlib.sha256(p.stdout).hexdigest(), bytes=len(p.stdout),
                            stderr=p.stderr.decode(errors="replace")))
        (folder/"commands.json").write_text(json.dumps(records,indent=2))
        p.check_returncode()
        return p.stdout
    run(["shell","getconf","PAGE_SIZE"],"page.txt")
    run(["shell","perfetto","--version"],"version.txt")
    run(["shell","perfetto","--query"],"query.txt")
    tag = "faceos-m6-" + uuid.uuid4().hex
    cfg = "/data/misc/perfetto-configs/" + tag + ".pbtxt"
    out = "/data/misc/perfetto-traces/" + tag + ".pftrace"
    run(["push",str(Path(__file__).with_name("probe.pbtxt")),cfg],"push.txt")
    try:
        run(["shell","perfetto","--txt","-c",cfg,"-o",out],"capture.txt")
        trace = run(["exec-out","cat",out],"system.pftrace")
        if not trace: raise ValueError("empty Perfetto trace")
    finally:
        run(["shell","rm","-f",cfg,out],"cleanup.txt")
    text = run(["shell","atrace","-t","1","sched","binder_driver"],"atrace.txt")
    counts = {k:text.count(k.encode()+b":") for k in
              ("sched_switch","sched_waking","binder_transaction","binder_transaction_received")}
    return dict(commands=records,atrace_counts=counts)
if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb")
    p.add_argument("local_folder",type=Path)
    a=p.parse_args()
    print(json.dumps(probe(a.adb,a.local_folder),indent=2))
