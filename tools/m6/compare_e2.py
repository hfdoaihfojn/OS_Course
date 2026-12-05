"""Equal-weight balanced pairs. Do not pool camera and synthetic workloads."""
import json
from pathlib import Path
from statistics import mean
import sys
from e2_metrics import report
from window_metrics import require


def compare(root):
    groups={}
    for i in range(1,9):
        folder=root/f"run-{i:02}"
        r=report(folder)
        require(json.loads(json.dumps(r))==json.loads((folder/"metrics.json").read_bytes()),"saved metrics")
        c=r["condition"]
        side=groups.setdefault(c["source"],{"local":[],"remote":[]})
        side[c["execution"]].append({
            "run":i,"ui_n":len(r["ui_ids"]),"e2e_ms":r["ms"]["callback_to_ui"]["mean"],
            "p95_ms":r["ms"]["callback_to_ui"]["p95"],"ui_fps":r["fps"]["UI_APPLIED"],
            "cpu_pct":r["totals"]["cpu_pct"]["mean"],"pss_mib":r["totals"]["pss_kib"]["mean"]/1024,
            "worker_ms":r["ms"]["worker"]["mean"],
            **{k:r["ms"][k]["mean"] for k in ("shared_write","shared_read","submit_to_accept","callback_delivery") if k in r["ms"]}})
    for group in groups.values():
        require(len(group["local"])==len(group["remote"])==2,"balanced pairs")
        group["means"]={arm:{k:mean(x[k] for x in group[arm]) for k in group[arm][0] if k not in ("run","ui_n")} for arm in ("local","remote")}
        group["remote_minus_local"]={k:group["means"]["remote"][k]-v for k,v in group["means"]["local"].items()}
    return groups

if __name__=="__main__":
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
