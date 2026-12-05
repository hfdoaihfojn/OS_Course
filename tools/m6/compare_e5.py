"""Recompute all E5 rounds before producing equal-round condition summaries."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

from e5_metrics import report
from window_metrics import require


def compare(root):
    groups=defaultdict(list)
    frozen=json.loads((root/"freeze.json").read_bytes())
    require(len(frozen["order"])==12,"expected twelve rounds")
    sessions=set()
    for i,condition in enumerate(frozen["order"],1):
        source,arm,q,policy=condition
        d=root/f"run-{i:02}"
        result=report(d)
        require(json.loads(json.dumps(result))==json.loads((d/"metrics.json").read_bytes()),"metrics differ")
        with (d/"events.jsonl").open(encoding="utf8") as stream:
            first=json.loads(stream.readline())
        require(first["session"] not in sessions,"reused session")
        sessions.add(first["session"])
        counted=result["offer_cohort"]
        offered=sum(counted.values())
        dropped=sum(counted.get(k,0) for k in ("DROPPED_QUEUED","DROPPED_NEW"))
        ms=result["ms"];count=result["counts"];fps=result["fps"]
        groups[(source,q,policy)].append(dict(round=i,ui_n=len(result["ui_ids"]),proxies=result["proxies"],
            dispatch=count["DISPATCH"],released=count["PHYSICAL_RELEASED"],offer_n=offered,dropped_n=dropped,
            all_drop_old=count.get("DROPPED_QUEUED",0),all_drop_new=count.get("DROPPED_NEW",0),
            drop_pct=100*dropped/offered,source_fps=fps["CAMERA_OFFER"],result_fps=fps["CAMERA_RESULT"],ui_fps=fps["UI_APPLIED"],
            age_ms=ms["callback_to_ui"]["mean"],age_p95_ms=ms["callback_to_ui"]["p95"],
            latest_gap_ms=result["latest_source_gap_ms"]["mean"],queue_ms=result["dispatched_wait_ms"]["mean"],
            queue_depth=result["queue_depth"]["time_mean"],max_depth=result["queue_depth"]["max"],
            cpu_pct=result["totals"]["cpu_pct"]["mean"],pss_mib=result["totals"]["pss_kib"]["mean"]/1024))
    require(len(groups)==6 and all(len(v)==2 for v in groups.values()),"equal replication")
    out=[]
    for (source,q,policy),rounds in sorted(groups.items()):
        totals={k:sum(r[k] for r in rounds) for k in ("ui_n","proxies","dispatch","released","offer_n","dropped_n","all_drop_old","all_drop_new")}
        avgs={k:mean(r[k] for r in rounds) for k in rounds[0] if k not in totals and k not in ("round","max_depth")}
        out.append(dict(source=source,queue=q,policy=policy,rounds=rounds,totals=totals,means=avgs))
    return out

if __name__=="__main__":
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
