"""Verify all sealed rounds; aggregate the four regular windows separately from traces."""
from pathlib import Path
import json
from statistics import mean
from run_e4 import metrics, BATCH, ORDER
from window_metrics import require


def compare(root):
    cfg=json.loads((root/"freeze.json").read_bytes())
    require(cfg["order"]==list(map(list,ORDER)),"frozen order")
    result=[]; sessions=set()
    for i,(_,_,arm,trace) in enumerate(ORDER,1):
        d=root/f"run-{i:02}"
        m=metrics(d)
        require(json.loads(json.dumps(m))==json.loads((d/"metrics.json").read_bytes()),"saved metrics")
        service_rows=[json.loads(line) for line in (d/"resources.jsonl").read_bytes().splitlines()]
        session=service_rows[0]["session"]
        require(session not in sessions,"reused session")
        sessions.add(session)
        post=json.loads((d/"post.json").read_bytes())
        result.append(dict(round=i,intra=arm,trace=trace,ui_n=len(m["ui_ids"]),proxies=m["proxies"],
            dispatch=m["counts"]["DISPATCH"],released=m["counts"]["PHYSICAL_RELEASED"],
            ui_fps=m["fps"]["UI_APPLIED"],e2e=m["ms"]["callback_to_ui"]["mean"],p95=m["ms"]["callback_to_ui"]["p95"],
            worker=m["ms"]["worker"]["mean"],ort=m["ort_sum_ms"]["mean"],
            models={k:v["mean"] for k,v in m["ms"].items() if k.startswith("ort_")},
            cpu=m["totals"]["cpu_pct"]["mean"],pss=m["totals"]["pss_kib"]["mean"]/1024,
            closed_pss=service_rows[-1]["pss_kib"]/1024,post_pss=[p["pss_kib"]/1024 for p in post],post_fd=[p.get("fd") for p in post],
            post_threads=[p.get("threads") for p in post]))
    overall={}
    for arm in (1,2):
        group=[r for r in result if r["intra"]==arm and not r["trace"]]
        overall[str(arm)]={k:mean(r[k] for r in group) for k in ("ui_fps","e2e","p95","worker","ort","cpu","pss")}
    return dict(rounds=result,regular_means=overall)

if __name__=="__main__":
    import sys
    print(json.dumps(compare(Path(sys.argv[1]) if len(sys.argv)>1 else BATCH),indent=2))
