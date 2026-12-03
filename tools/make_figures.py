"""Figures of the descriptor guide (docs/descriptors.md), drawn from synthetic particles.

    python -m pip install matplotlib        # not a dependency of pySHAPE
    python tools/make_figures.py            # writes docs/images/guide-*.png, prints the numbers

Needs the ``analysis`` and ``voxel`` extras (SciPy, scikit-image). Every number quoted in
docs/descriptors.md is printed by this script; run it again after changing a descriptor.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
OUT = ROOT / "docs" / "images"

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Ellipse, Patch, Polygon  # noqa: E402

from make_synthetic_assets import cuboid, icosphere, rough_particle, subdivide_flat, torus  # noqa: E402
from pyshape import (  # noqa: E402
    analyze_mesh, fitted_ellipsoid, geometric_ellipsoid, inertia_ellipsoid, mesh_grey,
    mesh_label, min_volume_box, pca_box,
)
from pyshape.form import ANGELIDAKIS_LIMIT, ZINGG_LIMIT, form_class  # noqa: E402

# Reference palette of the dataviz method (light surface): categorical slots 1-3, text inks.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, FILL = "#191919", "#666666", "#e3e3e3", "#d9d9d9"
DPI = 150
plt.rcParams.update({
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
})


def cylinder(radius: float, height: float, n: int = 64):
    """Closed cylinder along z, centred on the origin, outward-oriented."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.c_[radius * np.cos(t), radius * np.sin(t)]
    nodes = np.vstack([np.c_[ring, np.full(n, -height / 2)], np.c_[ring, np.full(n, height / 2)],
                       [[0, 0, -height / 2], [0, 0, height / 2]]])
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += [[i, j, n + j], [i, n + j, n + i], [2 * n, j, i], [2 * n + 1, n + i, n + j]]
    return nodes, np.array(faces)


def prism(outline, height: float):
    """Vertices of a prism over a polygon (the boxes need only the vertices)."""
    outline = np.asarray(outline, float)
    k = len(outline)
    nodes = np.vstack([np.c_[outline, np.zeros(k)], np.c_[outline, np.full(k, height)]])
    return nodes, k


def l_prism():
    """L-shaped prism, 0.8 thick: its vertices are all that the boxes need."""
    outline = [[0, 0], [4, 0], [4, 0.8], [0.8, 0.8], [0.8, 2.5], [0, 2.5]]
    nodes, _ = prism(outline, 0.8)
    return np.asarray(outline, float), nodes


def save(fig, name: str) -> None:
    path = OUT / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KiB)")


def box_outline(box, axes=(1, 2)):
    """Corners, in the xy plane, of the rectangle spanned by two edges of an oriented box."""
    spans = np.array([box.short, box.intermediate, box.long])
    d = box.directions
    u, v = d[axes[0]][:2] * spans[axes[0]] / 2, d[axes[1]][:2] * spans[axes[1]] / 2
    c = box.center[:2]
    return np.array([c - u - v, c + u - v, c + u + v, c - u + v])


def figure_boxes() -> None:
    outline, nodes = l_prism()
    boxes = {"PCA box": (pca_box(nodes), BLUE, "--"), "Minimum-volume box": (min_volume_box(nodes), ORANGE, "-")}
    print("\n[boxes] L-shaped prism, 0.8 thick")
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.add_patch(Polygon(outline, closed=True, facecolor=FILL, edgecolor=INK2, linewidth=0.8))
    for label, (box, colour, style) in boxes.items():
        turn = (np.degrees(np.arctan2(box.directions[2][1], box.directions[2][0])) + 90) % 180 - 90
        print(f"  {label}: S x I x L = {box.short:.2f} x {box.intermediate:.2f} x {box.long:.2f}, "
              f"volume {box.volume:.2f}, L turned {turn:.1f} degrees from x")
        ax.add_patch(Polygon(box_outline(box), closed=True, fill=False, edgecolor=colour,
                             linewidth=2, linestyle=style,
                             label=f"{label}: {box.intermediate:.2f} × {box.long:.2f}, volume {box.volume:.2f}"))
    corners = np.vstack([box_outline(box) for box, _, _ in boxes.values()])
    ax.set_aspect("equal")
    ax.set_xlim(corners[:, 0].min() - 0.2, corners[:, 0].max() + 0.2)
    ax.set_ylim(corners[:, 1].min() - 0.2, corners[:, 1].max() + 0.2)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.13), fontsize=8)
    ax.set_title("Seen along S: the particle (grey) and its two boxes", loc="left", fontsize=9)
    save(fig, "guide-boxes.png")


def figure_cube_pca() -> None:
    from scipy.spatial.transform import Rotation

    nodes, _ = cuboid(1, 1, 1)
    rotations = Rotation.random(400, random_state=1).as_matrix()
    volumes = np.array([pca_box(nodes @ r.T).volume for r in rotations])
    minimal = np.array([min_volume_box(nodes @ r.T).volume for r in rotations[:20]])
    print("\n[cube] unit cube in 400 random orientations")
    print(f"  PCA box volume: min {volumes.min():.2f}, median {np.median(volumes):.2f}, "
          f"max {volumes.max():.2f}; minimum-volume box (20 orientations): "
          f"{minimal.min():.6f} to {minimal.max():.6f}")
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    ax.hist(volumes, bins=np.arange(1.0, 4.85, 0.1), color=BLUE, edgecolor="white", linewidth=1,
            label="PCA box, 400 random orientations")
    ax.axvline(1.0, color=ORANGE, linewidth=2, label="Minimum-volume box (every orientation)")
    ax.set_xlabel("Box volume (unit cube, volume 1)")
    ax.set_ylabel("Orientations")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", fontsize=8)
    save(fig, "guide-cube-pca.png")


def particles():
    sphere, sphere_faces = icosphere(4)
    return {
        "cube": cuboid(1, 1, 1),
        "ellipsoid 3:2:1": (sphere * [3, 2, 1], sphere_faces),
        "cuboid 4:2:1": cuboid(4, 2, 1),
        "disc": cylinder(2, 0.5),
        "rod": cylinder(0.4, 4),
        "rough particle": rough_particle(),
        "torus 3:1": torus(3, 1),
        "sphere": (sphere, sphere_faces),
    }


def figure_zingg(values) -> None:
    shown = ["cube", "ellipsoid 3:2:1", "cuboid 4:2:1", "disc", "rod", "rough particle"]
    print("\n[zingg] minimum-volume box; classes: Angelidakis et al. (2022) / Zingg (1935)")
    fig, ax = plt.subplots(figsize=(5.0, 5.0))
    # Angelidakis et al. (2022): flatness or elongation (Eq. 5) above 0.2.
    x, y = np.meshgrid(np.linspace(0.001, 1, 600), np.linspace(0.001, 1, 600))
    flatness = y / (x + y) - x * y / (1 + x * y)          # a = 1, b = y, c = x y
    elongation = x / (x + y) - x * y / (1 + x * y)
    for field in (flatness, elongation):
        ax.contour(x, y, field, levels=[ANGELIDAKIS_LIMIT], colors=INK, linewidths=1.2)
    ax.axvline(ZINGG_LIMIT, color=INK2, linestyle=(0, (4, 3)), linewidth=1)
    ax.axhline(ZINGG_LIMIT, color=INK2, linestyle=(0, (4, 3)), linewidth=1)
    for text, (tx, ty) in {"flat": (0.08, 0.90), "compact": (0.76, 0.80),
                           "bladed": (0.08, 0.05), "elongated": (0.80, 0.05)}.items():
        ax.text(tx, ty, text, color=INK2, fontsize=10, fontstyle="italic")
    offsets = {"cube": (-8, -4, "right"), "ellipsoid 3:2:1": (-8, 7, "right"),
               "cuboid 4:2:1": (8, -12, "left"), "disc": (8, -12, "left"),
               "rod": (-8, 4, "right"), "rough particle": (8, 2, "left")}
    for name in shown:
        v = values[name]
        si, il = v["zingg_SI"], v["zingg_IL"]
        classes = (form_class(v["axis_S"], v["axis_I"], v["axis_L"]),
                   form_class(v["axis_S"], v["axis_I"], v["axis_L"], "zingg"))
        print(f"  {name}: S/I {si:.3f}, I/L {il:.3f}: {classes[0]} / {classes[1]}")
        ax.plot(si, il, "o", markersize=7, color=BLUE, markeredgecolor="white", markeredgewidth=1.5,
                clip_on=False, zorder=3)
        dx, dy, ha = offsets[name]
        ax.annotate(name, (si, il), xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=8)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.set_xlabel("S / I")
    ax.set_ylabel("I / L")
    ax.plot([], [], color=INK, linewidth=1.2, label="Angelidakis et al. (2022): index 0.2")
    ax.plot([], [], color=INK2, linestyle=(0, (4, 3)), linewidth=1, label="Zingg (1935): ratio 2/3")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.11), fontsize=8, ncol=2)
    save(fig, "guide-zingg.png")


def figure_orientation(values) -> None:
    shown = ["sphere", "cuboid 4:2:1", "disc", "rod", "rough particle", "torus 3:1"]
    print("\n[orientation] C, F, E of the surface orientation tensor")
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    for row, name in enumerate(reversed(shown)):
        v = values[name]
        parts = [v["orientation_C"], v["orientation_F"], v["orientation_E"]]
        print(f"  {name}: C {parts[0]:.3f}, F {parts[1]:.3f}, E {parts[2]:.3f}")
        left = 0.0
        for value, colour in zip(parts, (BLUE, ORANGE, AQUA)):
            ax.barh(row, value, left=left, height=0.62, color=colour, edgecolor="white", linewidth=2)
            if value >= 0.1:
                ax.text(left + value / 2, row, f"{value:.2f}", ha="center", va="center",
                        color="white" if colour == BLUE else INK, fontsize=8)
            left += value
    ax.set_yticks(range(len(shown)), list(reversed(shown)))
    ax.set_xlim(0, 1)
    ax.set_xlabel("Share of 1 (C + F + E = 1)")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    handles = [Patch(color=c, label=t) for t, c in
               (("C compactness", BLUE), ("F flakiness", ORANGE), ("E elongation", AQUA))]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, fontsize=8)
    save(fig, "guide-orientation.png")


def slice_segments(nodes, faces, z0: float):
    """Segments where the plane z = z0 cuts the triangles."""
    tri = nodes[faces]
    d = tri[:, :, 2] - z0
    segments = []
    for t, s in zip(tri, d):
        points = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (s[i] < 0) != (s[j] < 0):
                w = s[i] / (s[i] - s[j])
                points.append(t[i] + w * (t[j] - t[i]))
        if len(points) == 2:
            segments.append([points[0][:2], points[1][:2]])
    return np.array(segments)


def figure_meshing() -> None:
    from scipy import ndimage

    radius, size, sub = 8.0, 28, 6
    centre = np.array([size / 2 + 0.3, size / 2 + 0.1, size / 2 - 0.2])  # off the voxel grid
    offsets = (np.arange(sub) + 0.5) / sub - 0.5
    z, y, x = np.meshgrid(np.arange(size), np.arange(size), np.arange(size), indexing="ij")
    inside = np.zeros((size,) * 3)
    for dz in offsets:  # fraction of each voxel inside the sphere: an ideal scan
        for dy in offsets:
            for dx in offsets:
                inside += ((x + dx - centre[0]) ** 2 + (y + dy - centre[1]) ** 2
                           + (z + dz - centre[2]) ** 2) <= radius ** 2
    inside /= sub ** 3
    grey = 50 + 150 * inside          # pore 50, grain 200, surface level 125
    mask = inside >= 0.5
    meshes = {"mask": (mesh_label(mask, (1, 1, 1)), ORANGE, "-"),
              "blur (σ 0.7 voxel)": (mesh_label(mask, (1, 1, 1), blur=0.7), AQUA, "-"),
              "grey": (mesh_grey(grey, 125.0, (1, 1, 1), allowed=ndimage.binary_dilation(mask)), BLUE, "-")}
    exact_volume, exact_area = 4 / 3 * np.pi * radius ** 3, 4 * np.pi * radius ** 2
    print(f"\n[meshing] sphere of radius {radius:g} voxels, ideal scan (partial-volume grey values)")
    k = int(round(centre[2]))
    fig, ax = plt.subplots(figsize=(5.0, 5.0))
    ax.imshow(grey[k], cmap="gray", vmin=0, vmax=255, origin="lower",
              extent=(-0.5, size - 0.5, -0.5, size - 0.5), interpolation="nearest")
    for label, ((nodes, faces), colour, style) in meshes.items():
        v = analyze_mesh(nodes, faces).values
        print(f"  {label}: volume {v['volume'] / exact_volume - 1:+.1%}, surface area "
              f"{v['surface_area'] / exact_area - 1:+.1%}, Wadell sphericity {v['sphericity_wadell']:.3f}")
        ax.add_collection(LineCollection(slice_segments(nodes, faces, k), colors=colour,
                                         linewidths=2, linestyles=style))
        ax.plot([], [], color=colour, linewidth=2,
                label=f"{label}: area {v['surface_area'] / exact_area - 1:+.1%}, "
                      f"sphericity {v['sphericity_wadell']:.3f}")
    t = np.linspace(0, 2 * np.pi, 400)
    r = np.sqrt(radius ** 2 - (k - centre[2]) ** 2)
    ax.plot(centre[0] + r * np.cos(t), centre[1] + r * np.sin(t), color="white", linewidth=1,
            linestyle=(0, (2, 2)))
    handles, _ = ax.get_legend_handles_labels()
    handles.append(Line2D([], [], color=INK2, linewidth=1, linestyle=(0, (2, 2)),
                          label="exact sphere (white on the image)"))
    ax.set_xlim(centre[0] - radius - 2, centre[0] + radius + 2)
    ax.set_ylim(centre[1] - radius - 2, centre[1] + radius + 2)
    ax.set_xlabel("x (voxels)")
    ax.set_ylabel("y (voxels)")
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, -0.11), fontsize=8)
    save(fig, "guide-meshing.png")


def figure_ellipsoids() -> None:
    cases = {"cuboid 4 × 2 × 1 (98 vertices)": subdivide_flat(*cuboid(4, 2, 1), 2),
             "rod: cylinder of radius 0.4, length 4": cylinder(0.4, 4)}
    methods = {"inertia-equivalent": (inertia_ellipsoid, INK2, (0, (4, 3))),
               "algebraic fit (as SHAPE)": (fitted_ellipsoid, ORANGE, "-"),
               "geometric fit": (geometric_ellipsoid, BLUE, "-")}
    print("\n[ellipsoids] semi-axes a, b, c")
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.0))
    for ax, (title, (nodes, faces)) in zip(axes, cases.items()):
        print(f"  {title}")
        # Seen along S: the long axis across (x for the cuboid, z for the rod).
        rod = title.startswith("rod")
        view = (2, 0) if rod else (0, 1)
        lo, hi = nodes[:, view].min(axis=0), nodes[:, view].max(axis=0)
        ax.add_patch(Polygon([lo, (hi[0], lo[1]), hi, (lo[0], hi[1])], closed=True,
                             facecolor=FILL, edgecolor=INK2, linewidth=0.8))
        failed = []
        for label, (fit, colour, style) in methods.items():
            try:
                e = fit(nodes, faces)
            except ValueError as exc:
                print(f"    {label}: unavailable ({exc})")
                failed.append(label)
                continue
            print(f"    {label}: {e.a:.3f}, {e.b:.3f}, {e.c:.3f}; S/I {e.c / e.b:.3f}, I/L {e.b / e.a:.3f}")
            long_dir = e.directions[2]
            assert abs(abs(long_dir[view[0]]) - 1) < 1e-3, "ellipsoid not aligned with the view"
            ax.add_patch(Ellipse(e.center[list(view)], 2 * e.a, 2 * e.b, fill=False, edgecolor=colour,
                                 linewidth=2, linestyle=style))
            ax.plot([], [], color=colour, linewidth=2, linestyle=style,
                    label=f"{label}: S/I {e.c / e.b:.2f}, I/L {e.b / e.a:.2f}")
        for label in failed:
            ax.plot([], [], color="none", label=f"{label}: no ellipsoid (hyperboloid)")
        ax.set_aspect("equal")
        ax.set_xlim(-4.4, 4.4)  # the same scale in both panels
        ax.set_ylim(-1.8, 1.8)
        ax.set_title(title, loc="left", fontsize=9)
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.2), fontsize=7.5)
    save(fig, "guide-ellipsoids.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    values = {name: analyze_mesh(*mesh, axes="min_volume").values for name, mesh in particles().items()}
    figure_boxes()
    figure_cube_pca()
    figure_zingg(values)
    figure_orientation(values)
    figure_meshing()
    figure_ellipsoids()


if __name__ == "__main__":
    main()
