"""Generate or check public synthetic reference rows against the frozen evaluation functions."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from calibration import replay_pad
from replay_identity_capture import identity_verdict
from identity_sequence import evaluate

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "app/src/policyParity/resources/m4-frozen-v1.csv"
CONFIG = ROOT / "docs/evidence/m4/independent-freeze-20261118/selected-config.json"
PIN = "bf43e4c071c92abbf429e5daba1c42a6648f15ae80ba85729c354c946a07e35b"


def frame(t, pad=.95, cosine=1, n=1, outcome="model_result", epoch=1, target=1, version=8):
    return dict(t=t, pad=pad, cosine=cosine, n=n, outcome=outcome, epoch=epoch, target=target, version=version)


def scenarios():
    def series(times, **kwargs):
        return [frame(t, **kwargs) for t in times]
    def empty(t, outcome):
        return frame(t, None, None, 0, outcome, target=-1, version=-1)
    base = [0, 500, 1000, 1500, 2000]
    yield "known_stable_boundary", "known", series(base)
    yield "known_span_999", "known", series([0, 450, 1000, 1500, 1999])
    yield "ever_wrong_then_rejected", "unknown", series(base[:3]) + series([1500,2000,2500], cosine=0)
    yield "screen_live_then_attack", "screen", series(base[:3]) + series([1500,2000,2500], pad=.20)
    yield "interruptions", "known", [empty(i*220, k) for i,k in enumerate((
        "no_face","multiple_faces","no_result","model_error","cancelled_at_stop","cancelled_before_run","cancelled_stale_result","input_error"))] + series([2000,2500,3000])
    yield "model_error_interrupts_live", "known", series(base[:3]) + [empty(1100,"model_error")] + series([1200,1400])
    yield "gap_1501", "known", series([0,500,2001,2501,3001])
    yield "gap_1500", "known", series([0,500,2000,2500,3000])
    yield "stop_new_epoch", "known", series(base[:3]) + [empty(1100,"cancelled_at_stop")] + series([1200,1700,2200],epoch=2)
    yield "target_switch", "known", series(base[:3])+series([1500,2000,2500],target=2,cosine=0)
    yield "replace_then_delete", "known", series(base[:3])+series([1500,2000,2500],version=9,cosine=0)+series([3000,3500,4000],version=10,n=0,cosine=None)
    yield "uncalibrated_multi", "unknown", series(base,n=2)
    yield "no_pad_decision", "known", series(base,pad=.7)
    yield "whole_window", "known", series(range(0,15001,1000))
    yield "threshold_equal", "known", series(base,cosine=.5)


def generate():
    raw = CONFIG.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("wrong frozen configuration")
    c = json.loads(raw)
    rows = []
    for name, truth, samples in scenarios():
        prefix, decisions = [], []
        for i, f in enumerate(samples, 1):
            row = dict(time_ms=f["t"], session=name, epoch=f["epoch"], target=f["target"],
                       frame_id=i, template_version=f["version"], config_version=PIN, score=f["pad"])
            prefix.append(row)
            p = replay_pad(prefix,c["pad"],c["candidate"]["live"],c["candidate"]["attack"])
            live = p["events"][-1] == "live"
            state = f["outcome"]
            if state == "model_result":
                state = "attack" if p["events"][-1]=="attack" else "insufficient"
                if live:
                    # Outside the frozen single-template population, apply the explicit diagnostic gate.
                    state = "uncertain" if f["n"]>1 else identity_verdict(
                        f["n"], f["cosine"], None, c["candidate"]["identity_threshold"], None)
            identity = "owner" if state=="accepted" else None
            decisions.append(dict(row,state=state,accepted_identity=identity,pad_valid=live,calibrated=True))
            metrics = evaluate(decisions, None if truth=="unknown" else "owner", **c["observation"], capture_end_ms=f["t"])
            wrong = metrics["ever_wrong_accept"] or (truth=="screen" and metrics["frame_counts"].get("correct_accept",0)>0)
            rows.append([name,truth,i,f["t"],f["epoch"],f["target"],f["version"],f["n"],f["outcome"],
                         f["pad"],f["cosine"],state,int(p["ever_live"]),int(wrong),
                         metrics["time_to_stable_correct_ms"] if truth=="known" else None,
                         int(truth=="unknown" and metrics["stable_unknown_rejection"]),
                         int(all(d["state"] not in ("unknown","uncertain","attack","accepted") for d in decisions)),
                         int(metrics["truncated"])])
    out = io.StringIO()
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow("scenario truth id ms epoch target version candidates event pad cosine state ever_live ever_wrong stable_at stable_unknown no_decision truncated".split())
    writer.writerows(rows)
    return out.getvalue(),len(rows)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate",action="store_true")
    args=parser.parse_args()
    value,n=generate()
    if args.generate:
        FIXTURE.parent.mkdir(parents=True,exist_ok=True)
        with FIXTURE.open("x",encoding="ascii",newline="") as f:
            f.write(value)
    if FIXTURE.read_text(encoding="ascii") != value:
        raise ValueError("synthetic frame/presentation reference differs")
    print(f"PASS {n} synthetic prefixes / {len(list(scenarios()))} presentations; frozen config {PIN}")
