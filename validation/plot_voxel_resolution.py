"""Plot the voxel-resolution study: worst error against voxels across, one line per meshing.

    python validation/plot_voxel_resolution.py

Reads ``validation/results/voxel_resolution.csv`` (written by ``voxel_study.py``)
and writes ``docs/images/voxel-resolution.png``: three panels (volume, surface
area, principal dimensions S, I, L), each with the largest absolute error over
the four particles and five repeats at each size, and the tolerances from which
a meshing counts as reliable (volume 2 %, S, I, L 5 %).

Needs matplotlib, which is not a dependency of pySHAPE:
``python -m pip install matplotlib``.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "validation" / "results" / "voxel_resolution.csv"
TARGET = ROOT / "docs" / "images" / "voxel-resolution.png"

# Meshings in the order of docs/validation.md, with the labels used there.
METHODS = {
    "mask": "mask (default)",
    "mask_taubin10": "mask, 10 Taubin passes",
    "mask_taubin20": "mask, 20 Taubin passes",
    "blur": "blur (σ = 0.7)",
    "grey": "grey (ideal scan)",
    "grey_taubin10": "grey, 10 Taubin passes",
}
# Categorical slots 1-6 of the reference palette, in fixed order; a marker per
# series so that identity does not rest on colour alone.
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
MARKERS = ["o", "s", "D", "^", "v", "P"]
PANELS = [
    ("Volume", ["volume_error"], 0.02),
    ("Surface area", ["surface_area_error"], None),
    ("S, I, L (PCA and minimum-volume boxes)",
     [f"{p}_{a}_error" for p in ("axis", "box") for a in "SIL"], 0.05),
]
TEXT, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def worst_errors() -> dict[str, dict[str, dict[int, float]]]:
    """Largest absolute error per panel, meshing and size, over particles and repeats."""
    worst: dict[str, dict[str, dict[int, float]]] = {
        title: defaultdict(dict) for title, _, _ in PANELS}
    with SOURCE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["failed"] or row["method"] not in METHODS:
                continue
            size = int(row["voxels_across"])
            for title, columns, _ in PANELS:
                error = max(abs(float(row[c])) for c in columns)
                by_size = worst[title][row["method"]]
                by_size[size] = max(by_size.get(size, 0.0), error)
    return worst


def main() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

    worst = worst_errors()
    plt.rcParams.update({"font.size": 9, "text.color": TEXT, "axes.labelcolor": TEXT,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.6), sharex=True)
    for ax, (title, _, tolerance) in zip(axes, PANELS):
        for (method, label), color, marker in zip(METHODS.items(), COLORS, MARKERS):
            points = sorted(worst[title][method].items())
            ax.plot([p[0] for p in points], [100 * p[1] for p in points], color=color,
                    linewidth=2, marker=marker, markersize=5, label=label,
                    markeredgecolor="white", markeredgewidth=0.8)
        if tolerance is not None:
            ax.axhline(100 * tolerance, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
            ax.annotate(f"tolerance {100 * tolerance:g} %", (100, 100 * tolerance),
                        xytext=(0, 3), textcoords="offset points", ha="right",
                        va="bottom", color=MUTED, fontsize=8)
        ax.set_title(title, loc="left", fontsize=9.5, color=TEXT)
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(FixedLocator([10, 15, 20, 30, 50, 70, 100]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
        ax.set_ylim(bottom=0)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:g} %"))
        ax.grid(True, axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(MUTED)
        ax.set_xlabel("voxels across (equivalent diameter)")
    axes[0].set_ylabel("largest error (4 particles × 5 repeats)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=6, frameon=False,
               fontsize=8.5, bbox_to_anchor=(0.5, 0.0), handlelength=2.2)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(TARGET, dpi=150, facecolor="white")
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
