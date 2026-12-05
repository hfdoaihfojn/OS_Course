"""Verify every delivered frame from the isolated fixed-target diagnostic."""
import json
import sys
from pathlib import Path


def verify(directory):
    reports=[]
    files=sorted(directory.glob("timeline-*.json"))
    if len(files)!=2:
        raise ValueError("two cold starts required")
    for number,(f,bindings) in enumerate(zip(files,(2,1)),1):
        if not f.name.startswith(f"timeline-{number}-"):
            raise ValueError("cold start identity")
        rows=json.loads(f.read_bytes())
        if set(r["bind"] for r in rows)!=set(range(bindings)):
            raise ValueError("binding coverage")
        for bind in range(bindings):
            group=[r for r in rows if r["bind"]==bind]
            start,*frames,end=group
            if start["kind"]!="before_bind" or start["expected"]!=0 or end["kind"]!="closed":
                raise ValueError("binding boundaries")
            if len({r["session"] for r in group})!=1:
                raise ValueError("mixed sessions")
            if len(frames)<40 or len(frames)!=end["frames"] or len(frames)!=end["closed"]:
                raise ValueError("frame count or release")
            prev=start["ns"]
            for n,r in enumerate(frames,1):
                if (r["kind"],r["n"],r["rotation"],r["width"],r["height"],r["full_crop_yuv"])!=("frame",n,0,640,480,True) or r["ns"]<prev:
                    raise ValueError("frame sequence/geometry")
                prev=r["ns"]
            reports.append(dict(pid=start["pid"],session=start["session"],target=start["target"],sensor_at_0=start["sensor_at_0"],first_rotation=frames[0]["rotation"],frames=len(frames),closed=end["closed"]))
    if len({r["session"] for r in reports})!=3 or reports[0]["pid"]!=reports[1]["pid"] or reports[1]["pid"]==reports[2]["pid"]:
        raise ValueError("cold versus rebind")
    return reports


if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
