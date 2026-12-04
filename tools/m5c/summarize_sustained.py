"""Summarize a completed single-process experiment without pooling different PIDs or cycles."""
import json
import statistics
from pathlib import Path

def summarize(rows):
    if [r["frame"] for r in rows] != list(range(1,25)):
        raise ValueError("missing, reordered or duplicate frame")
    if len({r["pid"] for r in rows})!=1 or len({r["request"] for r in rows})!=24:
        raise ValueError("PID or request mismatch")
    for r in rows:
        if r["low_memory"] or min(r["pss_kib"],r["main_pss_kib"])<=0 or r["sample_end_ms"]<r["sample_start_ms"]:
            raise ValueError("invalid sample or memory pressure")
    if any(a["sample_end_ms"]>b["sample_start_ms"] for a,b in zip(rows,rows[1:])):
        raise ValueError("overlapping frames")
    if any(min(a["pss_kib"],b["pss_kib"])>365762 for a,b in zip(rows,rows[1:])):
        raise ValueError("predeclared stop triggered")
    blocks=[statistics.median(r["pss_kib"] for r in rows[i:i+6]) for i in range(0,24,6)]
    return dict(pid=rows[0]["pid"],n=24,service_post_run_block_medians_kib=blocks,
                last_minus_second_block_kib=blocks[-1]-blocks[1],
                max_post_run_sample_kib=max(r["pss_kib"] for r in rows),
                max_sequential_combined_sample_kib=max(r["pss_kib"]+r["main_pss_kib"] for r in rows),
                max_pair_elapsed_ms=max(r["sample_end_ms"]-r["sample_start_ms"] for r in rows))
if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("trace",type=Path)
    print(json.dumps(summarize([json.loads(line) for line in ap.parse_args().trace.read_text().splitlines() if line.strip()]),indent=2))
