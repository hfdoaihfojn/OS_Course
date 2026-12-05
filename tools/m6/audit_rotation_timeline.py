"""Describe sampled CameraX state transitions on the same elapsed-realtime clock as frame arrivals."""
import json
import sys
from pathlib import Path

def summarize(directory):
    report=[]
    for path in sorted(directory.glob("timeline-*.json")):
        rows=json.loads(path.read_bytes())
        for binding in sorted({r["bind"] for r in rows}):
            group=sorted((r for r in rows if r["bind"]==binding),key=lambda r:r["ns"])
            states=[r for r in group if r["kind"]=="state"]
            frames=[r for r in group if r["kind"]=="frame"]
            if not states or not frames or any((r["width"],r["height"])!=(640,480) for r in frames):
                raise ValueError("missing state, frames, or wrong size")
            transitions=[]
            for r in states:
                values=[r[k] for k in ("display","provider","target","sensor_at_0","expected")]
                if not transitions or transitions[-1]["values"]!=values:
                    transitions.append(dict(ms_from_first_state=round((r["ns"]-states[0]["ns"])/1e6,3),values=values))
            first=frames[0]
            before=[r for r in states if r["ns"]<=first["ns"]]
            report.append(dict(file=path.name,bind=binding,pid=states[0]["pid"],states=len(states),frames=len(frames),
                               first_frame_ms=round((first["ns"]-states[0]["ns"])/1e6,3),first_rotation=first["rotation"],
                               observed_rotations=sorted({r["rotation"] for r in frames}),last_expected_before_frame=before[-1]["expected"] if before else None,
                               transitions=transitions))
    return report

if __name__=="__main__":
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
