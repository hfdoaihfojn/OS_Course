"""Produce a minimal protobuf witness for one already-correlated diagnostic request."""
import argparse
import json
from pathlib import Path
from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace
from request_trace import extract

def export(raw,trial,output,formal=False):
    evidence=extract(raw,trial,formal)
    tid=evidence["worker_tid"]
    lo,hi=evidence["worker_ns"]
    lower=min(evidence["worker_slices"][0][0],evidence["sent_ns"])
    upper=max(evidence["worker_slices"][-1][1],hi)
    txn={b[0] for b in evidence["binder"]}
    safe=Trace()
    for packet in Trace.FromString(raw.read_bytes()).packet:
        if packet.HasField("clock_snapshot") and packet.clock_snapshot.primary_trace_clock==6:
            p=safe.packet.add()
            p.clock_snapshot.primary_trace_clock=6
            for c in packet.clock_snapshot.clocks:
                if c.clock_id==6:p.clock_snapshot.clocks.add().CopyFrom(c)
        if not packet.HasField("ftrace_events"):continue
        old=packet.ftrace_events
        bundle=None
        for v in old.event:
            if not lower<=v.timestamp<=upper:continue
            kind=v.WhichOneof("event")
            if kind=="sched_switch" and tid in (v.sched_switch.prev_pid,v.sched_switch.next_pid):
                fields=dict(prev_pid=tid if v.sched_switch.prev_pid==tid else 0,
                            next_pid=tid if v.sched_switch.next_pid==tid else 0,prev_state=v.sched_switch.prev_state)
            elif kind=="sched_waking" and v.sched_waking.pid==tid:
                fields=dict(pid=tid,target_cpu=v.sched_waking.target_cpu)
            elif kind=="binder_transaction" and v.binder_transaction.debug_id in txn and v.pid==evidence["sender_tid"]:
                fields=dict(debug_id=v.binder_transaction.debug_id,to_proc=evidence["service_pid"])
            elif kind=="binder_transaction_received" and v.binder_transaction_received.debug_id in txn and v.pid==evidence["receiver_tid"]:
                fields=dict(debug_id=v.binder_transaction_received.debug_id)
            elif kind=="print" and evidence["marker"] and evidence["marker"] in v.print.buf:
                fields=dict(buf=v.print.buf)
            else:continue
            if bundle is None:
                bundle=safe.packet.add().ftrace_events
                bundle.cpu=old.cpu
            ev=bundle.event.add()
            ev.timestamp=v.timestamp
            ev.pid=v.pid if v.pid in (tid,evidence["sender_tid"],evidence["receiver_tid"]) else 0
            for key,value in fields.items():setattr(getattr(ev,kind),key,value)
    with output.open("xb") as f:f.write(safe.SerializeToString())
    replay=extract(output,trial,formal)
    if any(v!=replay[k] for k,v in evidence.items() if k!="trace_sha256"):
        raise ValueError("sanitized request differs")
    return dict(original_sha=evidence["trace_sha256"],public_sha=replay["trace_sha256"],request=evidence["request"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("raw","trial","output"):p.add_argument(name,type=Path)
    p.add_argument("--formal",action="store_true")
    a=p.parse_args()
    print(json.dumps(export(a.raw,a.trial,a.output,a.formal),indent=2))
