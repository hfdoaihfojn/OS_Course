"""Render the SCRFD interval from the archived K90 scheduler witness."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs/evidence/m6/e4-request73/witness.json"
OUTPUT = ROOT / "docs/reports/e4-request73.png"


def main():
    record = json.loads(SOURCE.read_bytes())
    model = "ort_scrfd_500m_kps"
    start, end = record["models_ns"][model]
    worker, candidate = str(record["worker"]), "15701"
    rows = []
    for tid in (worker, candidate):
        spans = [(max(a, start), min(b, end), cpu) for a, b, cpu in record["slices_ns"][tid]
                 if a < end and b > start]
        duration = sum(b - a for a, b, _ in spans)
        if duration != record["results"][model][tid]["on_ns"]:
            raise ValueError(f"On-CPU duration differs from the archived result for {tid}")
        rows.append(spans)
    overlap = [(max(a, c), min(b, d)) for a, b, cpu in rows[0] for c, d, other in rows[1]
               if cpu != other and max(a, c) < min(b, d)]
    parallel = sum(b - a for a, b in overlap)
    if parallel != record["results"][model][candidate]["parallel_worker_ns"]:
        raise ValueError("Cross-core overlap differs from the archived result")

    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if f in fonts)
    plt.rcParams.update({"font.family": font, "axes.unicode_minus": False})
    fig, axes = plt.subplots(2, figsize=(10.4, 5.6))
    fig.subplots_adjust(left=.21, right=.95, top=.78, bottom=.18, hspace=.93)
    fig.text(.055, .91, f"请求 73 的两个线程在不同 CPU 上同时运行了 {parallel / 1e6:.3f} ms",
             fontsize=18, weight="bold")
    for ax, xmax, title in zip(axes, ((end-start)/1e6, 10),
                               ("SCRFD 单次推理的完整窗口", "放大开始后的 10 毫秒"), strict=True):
        for y, spans, color in zip((2, 1, 0), (*rows, overlap), ("#25657b", "#648346", "#7059a0"), strict=True):
            ax.broken_barh([((s[0]-start)/1e6, (s[1]-s[0])/1e6) for s in spans],
                           (y-.26, .52), facecolors=color, edgecolors="none")
        ax.set_yticks([2, 1, 0], ["工作线程 15700 · CPU 6", "候选线程 15701 · CPU 0", "异核重叠"])
        ax.set(xlim=(0, xmax), ylim=(-.5, 2.5))
        ax.set_title(title, loc="left", fontsize=12)
        ax.tick_params(length=0, pad=4)
        ax.grid(axis="x", alpha=.16)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
    axes[-1].set_xlabel("距 SCRFD 调用开始的时间（ms）")
    fig.text(.055, .04, "K90 · run-06 · 空白表示该行对应的在核条件未满足。轨迹记录调度，无法区分算子计算与自旋。", fontsize=10)
    fig.savefig(OUTPUT, dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
