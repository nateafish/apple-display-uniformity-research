"""Private mirror maps from validated readback and camera series."""

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from bcal_camera import CORE, NEAR
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle


def plot(dest, lac, history, s3, camera):
    dest.mkdir(exist_ok=True, parents=True)
    ink, teal = "#1B365D", "#256C6B"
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
    cm = LinearSegmentedColormap.from_list(
        "lr", ["#264977", "#8FB3CB", "#F4F3EF", "#DB9484", "#A63A50"], N=257
    )
    fig = plt.figure(figsize=(10.0, 5.55), facecolor="white")
    fig.text(0.061, 0.928, "内屏分区与白场实拍的左右差", fontsize=12, weight="bold")
    fig.text(
        0.061,
        0.867,
        "每格对应一对镜像分区。横轴从中线向外，纵轴从上往下。绿框标出刘海下方的 80 对区域。",
        fontsize=9.5,
    )
    fig.text(0.94, 0.93, "J604   /   2026.12.20", ha="right", color=teal)
    for i, (data, title, unit, limit) in enumerate(
        [
            (lac, "LAC 补偿表", "左减右，码值", 1),
            (100 * np.expm1(history / 100), "LAH 历史计数", "左侧相对右侧，%", 16),
            (s3, "BCAL 第 3 项", "左减右，码值", 120),
            (100 * np.expm1(camera / 100), "相机白场 · 50 mm", "左侧相对右侧，%", 16),
        ]
    ):
        x = 0.062 + 0.232 * i
        ax = fig.add_axes([x, 0.331, 0.19, 0.432])
        fig.text(x + 0.095, 0.795, title, ha="center", fontsize=10.5, weight="bold")
        p = ax.pcolormesh(np.arange(26), np.arange(2, 35), data[CORE], cmap=cm, vmin=-limit, vmax=limit)
        ax.set_ylim(34, 2)
        ax.set_xticks([0, 5, 10, 15, 20, 25])
        ax.set_yticks([2, 10, 18, 26, 34])
        if i:
            ax.set_yticklabels([])
        else:
            ax.set_ylabel("分区行号")
        ax.tick_params(direction="out", length=3, labelsize=8)
        ax.add_patch(
            Rectangle((0, 2), 10, 8, fill=False, edgecolor=teal, linewidth=1.5, zorder=4, clip_on=False)
        )
        if i == 0:
            if not data.any():
                ax.text(12.5, 18, "左右差全为 0", ha="center", color=teal, fontsize=10)
            caption = "无空间变化" if not data.any() else "补偿码"
        elif i == 3:
            caption = "绿框内左高 %.2f%%" % (100 * np.expm1(camera[NEAR].mean() / 100))
        else:
            a = (history if i == 1 else s3)[NEAR]
            caption = f"绿框内与实拍 r = {np.corrcoef(a.ravel(), camera[NEAR].ravel())[0, 1]:.3f}"
        fig.text(x + 0.095, 0.249, unit, ha="center", fontsize=8.5)
        cax = fig.add_axes([x + 0.012, 0.204, 0.166, 0.017])
        cb = fig.colorbar(p, cax=cax, orientation="horizontal", ticks=[-limit, 0, limit])
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=8, length=2)
        fig.text(x + 0.095, 0.11, caption, ha="center", fontsize=9, color=teal)
    fig.text(
        0.061,
        0.035,
        "红色表示左高，蓝色表示右高。历史计数与亮度的单位不同。相关系数按镜像对数比计算，BCAL 使用原始码差。",
        fontsize=8.7,
    )
    for ext in ["png", "svg"]:
        fig.savefig(dest / ("LAC-camera." + ext), dpi=300)
    plt.close(fig)
