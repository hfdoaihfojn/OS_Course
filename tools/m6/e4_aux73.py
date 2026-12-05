"""Offline analysis restricted to E4 run-06, request 73. All durations in ns."""
import collections
import hashlib
import json
import sys
from pathlib import Path

from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace
from trace_integrity import inspect


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def count(windows, slices):
    output = {}
    for name, (lo, hi) in windows.items():
        clipped = {}
        for tid, spans in slices.items():
            clipped[tid] = [(max(lo, a), min(hi, b), cpu) for a, b, cpu in spans if a < hi and b > lo]
        model = {}
        for tid, active in clipped.items():
            overlaps = [(max(a, c), min(b, d), cpu, core) for a, b, cpu in active
                        for c, d, core in clipped["15700"] if max(a, c) < min(b, d) and tid != "15700"]
            need(all(cpu != core for _, _, cpu, core in overlaps), "two tasks on one CPU")
            model[tid] = dict(on_ns=sum(b-a for a,b,_ in active),
                              parallel_worker_ns=sum(b-a for a,b,_,_ in overlaps),
                              cores=sorted({cpu for _,_,cpu in active}))
        output[name] = model
    return output


def extract(d, raw):
    source = read(d/"trace-source.json")
    integrity = inspect(raw)
    need(integrity["complete"] and integrity["raw_sha"] == source["sha"] ==
         "df91f3623adbdb9845456c13b30b70166c899731141324a4f8c582cd1f1b5391", "trace integrity or identity")
    events = {e["state"]: e for e in rows(d/"events.jsonl") if e.get("request")==73}
    stage = events["REMOTE_STAGES"]
    windows = {k:v for k,v in json.loads(stage["digest"]).items() if k.startswith("ort_")}
    need(set(windows)=={"ort_scrfd_500m_kps","ort_minifas_v2","ort_edgeface_xxs"}, "models")
    tid = stage["remote_tid"]
    pid = stage["remote_pid"]
    need(tid==15700 and pid==15518 and stage["generation"]==1, "request binding")
    snapshots = rows(d/"resources.jsonl")
    need(all(s["pid"]==pid and s["session"]==stage["session"] for s in snapshots),"service identity")
    tasks = [{int(name.split(":")[0]) for name in s["tasks"]} for s in snapshots]
    ids = {15700,15701,15702,15703}
    need(tasks[1]-tasks[0]==ids and all(ids<=ts for ts in tasks[1:-1]) and
         tasks[-1]&ids=={tid}, "task lifetime")
    ticks = {s["service_proc"]["start_ticks"] for s in rows(d/"samples.jsonl") if s["service_proc"].get("pid")==pid}
    need(len(ticks)==1 and all(p["start_ticks"] in ticks and p["pid"]==pid for p in read(d/"post.json")), "PID reuse")
    trace = Trace.FromString(raw.read_bytes())
    need(any(p.HasField("clock_snapshot") and p.clock_snapshot.primary_trace_clock==6 and
             any(c.clock_id==6 for c in p.clock_snapshot.clocks) for p in trace.packet), "BOOTTIME")
    edges = collections.defaultdict(list)
    lo=min(a for a,b in windows.values()); hi=max(b for a,b in windows.values())
    worker_begin=events["REMOTE_RUN_START"]["remote_ns"]; worker_end=events["REMOTE_RESULT"]["remote_ns"]
    need(worker_begin <= lo < hi <= worker_end and all(a<b for a,b in windows.values()), "model times")
    for p in trace.packet:
        if not p.HasField("ftrace_events"): continue
        bundle = p.ftrace_events
        for ev in bundle.event:
            if not ev.HasField("sched_switch"): continue
            sw=ev.sched_switch
            for target, entering in [(sw.prev_pid,False),(sw.next_pid,True)]:
                if target in ids:
                    edges[target].append((ev.timestamp,entering,bundle.cpu))
    slices={}
    for target in sorted(ids):
        active=None
        spans=[]
        for t,entering,cpu in sorted(edges[target]):
            if entering:
                need(active is None, "double switch in")
                active=(t,cpu)
            elif active is not None:
                a,core=active
                need(core==cpu and a<=t, "broken CPU interval")
                if a<hi and t>lo: spans.append([a,t,cpu])
                active=None
            else:
                need(t<=lo, "unpaired switch out")
        need(active is None or active[0]>=hi, "unpaired window end")
        slices[str(target)]=spans
    return dict(request=73,session=stage["session"],generation=stage["generation"],pid=pid,
                start_ticks=ticks.pop(),worker=tid,clock="BOOTTIME",raw_sha256=source["sha"],loss=integrity["loss"],
                models_ns=windows,slices_ns=slices,results=count(windows,slices))


if __name__ == "__main__":
    d=Path(sys.argv[1])
    print(json.dumps(extract(d, Path(sys.argv[2])),indent=2))
