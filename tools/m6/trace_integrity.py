"""Inspect metadata from the original trace before producing the public excerpt."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace

def inspect(path):
    raw=path.read_bytes()
    t=Trace.FromString(raw)
    losses=Counter()
    buffers=[]
    ftrace={}
    event_types=Counter()
    for p in t.packet:
        if p.HasField("trace_stats"):
            for k in ("invalid_packets","chunks_discarded","patches_discarded","flushes_failed"):
                losses[k]=max(losses[k],getattr(p.trace_stats,k))
            for b in p.trace_stats.buffer_stats:
                buffers.append({"size":b.buffer_size,"written":b.bytes_written})
                for k in ("bytes_overwritten","chunks_discarded","trace_writer_packet_loss","oversized_packets_dropped","abi_violations"):
                    losses[k]=max(losses[k],getattr(b,k))
        if p.HasField("ftrace_stats"):
            s=p.ftrace_stats
            losses["parse_errors"]+=len(s.ftrace_parse_errors)
            losses["failed_events"]+=len(s.failed_ftrace_events)
            losses["unknown_events"]+=len(s.unknown_ftrace_events)
            for c in s.cpu_stats:
                ftrace.setdefault(c.cpu,{})[s.phase]=[c.overrun,c.commit_overrun,c.dropped_events]
        if p.HasField("ftrace_events"):
            b=p.ftrace_events
            losses["lost_bundle"]+=int(b.lost_events)
            losses["bundle_errors"]+=len(b.error)
            event_types.update(v.WhichOneof("event") for v in b.event)
    for cpu,phases in ftrace.items():
        if set(phases)!={1,2}:losses["missing_cpu_phase"]+=1
        else:
            for a,b in zip(phases[1],phases[2]):losses["cpu_counter_delta_absolute"]+=abs(b-a)
    ok=bool(buffers and ftrace and not any(losses.values()) and all(event_types[k] for k in
              ("binder_transaction","binder_transaction_received","sched_switch","sched_waking")))
    return dict(raw_sha=hashlib.sha256(raw).hexdigest(),packets=len(t.packet),buffers=buffers,
                cpu_counters=ftrace,loss=losses,event_types=event_types,complete=ok)
if __name__=="__main__":
    result=inspect(Path(sys.argv[1]))
    print(json.dumps(result,indent=2))
    sys.exit(0 if result["complete"] else 1)
