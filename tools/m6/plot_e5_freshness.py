"""Plot the archived E5 three-model comparisons (two rounds per policy)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs/evidence/m6/e5-k90-v1/comparison.json"
OUTPUT = ROOT / "docs/reports/e5-freshness.png"
POLICIES = [(1, "old", "队深 1 · 丢旧帧"), (2, "old", "队深 2 · 丢旧帧"), (2, "new", "队深 2 · 丢新帧")]


def main():
    families = {font.name for font in font_manager.fontManager.ttflist}
    font = next((f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if f in families), None)
    if font is None:
        raise RuntimeError("Install Microsoft YaHei or Noto Sans CJK SC to render Chinese labels")
    plt.rcParams.update({"font.family": font, "axes.unicode_minus": False, "font.size": 12})
    groups = {(x["queue"], x["policy"]): x for x in json.loads(SOURCE.read_bytes()) if x["source"] == "combined"}
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.9), gridspec_kw={"width_ratios": [1.25, 1]})
    fig.subplots_adjust(left=.16, right=.94, bottom=.27, top=.75, wspace=.25)
    fig.text(.055, .9, "同为每秒 4.2 个结果，画面新鲜度相差约 440 毫秒", fontsize=20, weight="bold")
    for ax, field, title, limit, fmt in zip(axes, ("age_ms", "ui_fps"),
            ("相机回调到 UI 应用（毫秒）", "UI 结果速率（个/秒）"), (850, 5.3), (".0f", ".1f")):
        ax.set_title(title, fontsize=12, loc="left", pad=12)
        for y, (queue, policy, _) in enumerate(POLICIES):
            group = groups[queue, policy]
            value = group["means"][field]
            ax.barh(y, value, height=.46, color="#c8dcdf")
            for offset, rnd in zip((-.07, .07), group["rounds"], strict=True):
                ax.plot(rnd[field], y + offset, "o", ms=4, color="#125761")
            ax.text(max(value, *(r[field] for r in group["rounds"])) + limit*.028,
                    y, format(value, fmt), va="center", fontsize=12)
        ax.set_xlim(0, limit)
        ax.set_ylim(2.5, -.5)
        ax.set_yticks(range(3), [row[2] for row in POLICIES] if ax is axes[0] else [])
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e3e7e8")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0)
    fig.legend(handles=[Line2D([], [], marker="o", lw=0, color="#125761", label="每轮均值")],
               loc="lower left", bbox_to_anchor=(.045, .105), frameon=False, fontsize=10)
    fig.text(.055, .075, "条长为两轮等权平均。K90 · 双进程 · 固定合成三模型输入 · 每轮有效窗口 5 秒", fontsize=10)
    fig.savefig(OUTPUT, dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
