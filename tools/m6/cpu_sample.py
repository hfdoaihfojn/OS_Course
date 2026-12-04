"""Read-only per-process CPU probe; call twice for the same live process."""
import argparse
import json
import subprocess
import time

def sample(adb,pid):
    def read(*args):
        return subprocess.check_output([adb,"shell",*args],text=True).strip()
    hz=int(read("getconf","CLK_TCK"))
    t0=time.monotonic_ns()
    stat=read("cat",f"/proc/{pid}/stat")
    t1=time.monotonic_ns()
    tail=stat[stat.rindex(")")+2:].split()  # first field here is #3 (state)
    if int(stat.split(" ",1)[0])!=pid or hz<=0: raise ValueError("PID or CLK_TCK")
    return dict(pid=pid,start_ticks=int(tail[19]),cpu_ticks=int(tail[11])+int(tail[12]),
                clock_hz=hz,host_mid_ns=(t0+t1)//2,read_span_ns=t1-t0)
def percent(a,b):
    if any(a[k]!=b[k] for k in ("pid","start_ticks","clock_hz")): raise ValueError("different process")
    delta=b["cpu_ticks"]-a["cpu_ticks"]
    wall=b["host_mid_ns"]-a["host_mid_ns"]
    if delta<0 or wall<=0 or a["clock_hz"]<=0: raise ValueError("invalid interval")
    return 100*delta*1e9/(a["clock_hz"]*wall)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb")
    p.add_argument("pid",type=int)
    args=p.parse_args()
    print(json.dumps(sample(args.adb,args.pid)))
