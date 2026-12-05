"""Replay the E5 ledger's arrival order and dispatch slots, without running the phone."""
import json
from collections import deque
from pathlib import Path

from window_metrics import distribution, require


def replay(events, capacity, drop_new=False, verify=False):
    """The queue starts empty. Each dispatch opportunity serves at most one item."""
    pending = deque()
    waits = []
    offered = dropped = peak = 0
    for ns, _, state, request in events:
        if state == "DISPATCH":
            if verify:
                require(pending and pending[0][1] == request, "archived dispatch differs")
            if pending:
                entered, _ = pending.popleft()
                waits.append(ns - entered)
            continue
        offered += 1
        full = capacity is not None and len(pending) == capacity
        rejects_new = full and drop_new
        if verify:
            require((state == "DROPPED_NEW") == rejects_new, "archived admission differs")
        if full:
            dropped += 1
            if rejects_new:
                continue
            pending.popleft()
        pending.append((ns, request))
        peak = max(peak, len(pending))
    require(offered == dropped + len(waits) + len(pending), "unaccounted frame")
    times = distribution([ns / 1e6 for ns in waits])
    return dict(offered=offered, dispatched=len(waits), dropped=dropped, pending=len(pending),
                peak=peak, mean_ms=times["mean"], p95_ms=times["p95"])


def compare_backlog(root):
    conditions = {}
    for number in range(1, 13):
        path = root / f"run-{number:02}"
        metrics = json.loads((path / "metrics.json").read_bytes())
        start, end = metrics["window_ns"]
        config = metrics["condition"]
        events = []
        with (path / "events.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                state = row.get("state")
                if state in ("QUEUED", "DROPPED_NEW", "DISPATCH") and row["ns"] < end:
                    events.append((row["ns"], row["record_seq"], state, row["request"]))
        events.sort()
        # Start with the actual warmup to verify the recorded policy and dispatched IDs.
        replay(events, config["queue"], config["policy"] == "new", verify=True)
        # Both counterfactuals instead start with the same empty queue at the window edge.
        window = [event for event in events if event[0] >= start]
        for key, cap in (("fifo", None), ("latest", 1)):
            result = replay(window, cap)
            require(result["dispatched"] > 0, "missing dispatch in E5 window")
            conditions.setdefault((config["source"], key), []).append(result)
    return conditions


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / "docs/evidence/m6/e5-k90-v1"
    for (source, rule), rounds in compare_backlog(root).items():
        print(source, rule, json.dumps(rounds))
