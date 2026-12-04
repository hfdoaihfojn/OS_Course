"""Collect attributable CPU intervals independently of the camera/inference threads."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from cpu_sample import percent, sample

def collect(adb,package,session,output,intervals):
    names=[package,package+":ai"]
    if intervals<1 or not session: raise ValueError("intervals/session")
    with output.open("x",encoding="utf8") as log:
        previous={}
        for index in range(intervals+1):
            for name in names:
                row=dict(session=session,index=index,process=name)
                try:
                    pid=int(subprocess.check_output([adb,"shell","pidof",name],text=True).strip())
                    value=sample(adb,pid)
                    utilization=percent(previous[name],value) if name in previous else None
                    row.update(status="observed",raw=value,cpu_percent=utilization)
                    previous[name]=value
                except (OSError,ValueError,subprocess.SubprocessError) as error:
                    row.update(status="failed",reason=str(error))
                    raise
                finally:
                    log.write(json.dumps(row)+"\n")
                    log.flush()
            if index<intervals:time.sleep(1)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("adb")
    p.add_argument("package")
    p.add_argument("session")
    p.add_argument("output",type=Path)
    p.add_argument("--intervals",type=int,default=2)
    a=p.parse_args()
    collect(a.adb,a.package,a.session,a.output,a.intervals)
