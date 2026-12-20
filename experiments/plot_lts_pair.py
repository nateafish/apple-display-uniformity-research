"""Plot the J604 experiment from sanitized summaries."""

import argparse
import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle


def plot(d, out):
    navy, red, teal, ink = "#1B365D", "#A63A50", "#2B7A78", "#2B2D42"
    mpl.rcParams.update(
        {
            "font.family": ["Times New Roman", "Songti SC"],
            "font.size": 9,
            "text.color": ink,
            "axes.labelcolor": ink,
            "axes.edgecolor": ink,
            "xtick.color": ink,
            "ytick.color": ink,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "path",
        }
    )
    fig = plt.figure(figsize=(10, 4.95))
    fig.text(0.05, 0.92, "内屏镜像亮块与白场左右差", weight="bold", fontsize=12, color=navy)
    fig.text(0.95, 0.925, "J604    /    2026.12.20", ha="right", color=teal)
    fig.text(
        0.05,
        0.85,
        "同一亮块左右交换。电流取系统报告的总量，减去同位置暗背景的读数。实拍为此前未加软件补偿的白场。",
    )
    ax = fig.add_axes([0.05, 0.42, 0.305, 0.365])
    ax.set(xlim=(0, 56), ylim=(36, 0))
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.add_patch(Rectangle((0, 0), 56, 36, color="#EEF2F7"))
    ax.add_patch(Rectangle((25, 0), 6, 1.2, color=ink))
    ax.axvline(28, color="#8D99AE", lw=0.6, ls="--")
    keys = ["near", "outer", "lower"]
    colors = [red, navy, teal]
    names = ["A  刘海下方", "B  上部外侧", "C  下部中央"]
    for i, k in enumerate(keys):
        z = d["optical"][k]
        col = z["mirror_columns"][0]
        y = z["rows"][0]
        for x in [28 - col - 8, 28 + col]:
            ax.add_patch(Rectangle((x, y), 8, 8, color=colors[i]))
            ax.text(
                x + 4,
                y + 4,
                "ABC"[i],
                ha="center",
                va="center",
                color="white",
                weight="bold",
                fontsize=10,
            )
    fig.text(0.202, 0.38, "每块约覆盖 8 × 8 个分区", ha="center")
    x = 0.47
    bars = fig.add_axes([x, 0.394, 0.453, 0.365])
    bars.set(xlim=(0, 5.25), ylim=(-0.55, 2.55), xticks=np.arange(6), yticks=[])
    bars.tick_params(direction="out", length=3.5, width=0.8)
    bars.set_xlabel("系统电流增量（mA）")
    for i, k in enumerate(keys):
        y = 2 - i
        bars.text(-0.15, y, names[i], ha="right", va="center", color=colors[i], weight="bold")
        for j, side in enumerate(["left", "right"]):
            val = d[k]["mA"][side + "_increment"]
            pos = y + (0.17 if not j else -0.17)
            bars.barh(
                pos,
                val,
                height=0.25,
                facecolor=colors[i] if not j else "white",
                edgecolor=colors[i],
                lw=0.9,
            )
            bars.text(
                val + 0.07, pos, ("左 " if not j else "右 ") + f"{val:.3f}", fontsize=8.5, va="center"
            )
    for i, k in enumerate(keys):
        x = 0.05 + i * 0.31
        z = d["optical"][k]
        fig.text(x, 0.23, names[i], color=colors[i], weight="bold", fontsize=10)
        fig.text(x, 0.17, f"BCAL 第 3 项左减右  {z['bcal_deltas'][2]:+.2f} 码")
        fig.text(x, 0.115, f"50 mm 白场左侧高  {z['camera_pct']['re106']:.2f}%")
    fig.text(
        0.05,
        0.033,
        "A 取首轮四对均值，扩大背景后另两对结果一致。B、C 各两对。C 两次电流差方向相反。图中电流为整屏汇总值。",
        fontsize=8.5,
    )
    out.mkdir(exist_ok=True, parents=True)
    for ext in ("png", "svg"):
        fig.savefig(out / ("BLM-mirror." + ext), dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    plot(json.loads(args.data.read_text()), args.out)
