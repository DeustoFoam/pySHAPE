"""Pictures of the examples gallery (docs/examples.md), drawn from the data in examples/assets.

    python -m pip install matplotlib        # not a dependency of pySHAPE
    python tools/make_gallery.py            # writes docs/images/gallery-*.png

Needs the ``analysis`` and ``voxel`` extras (SciPy, scikit-image, tifffile), as the
examples do. The particles are drawn from the STL files of examples/assets/synthetic,
the scan pictures from examples/assets/synthetic_scan; run it again after
regenerating those files or changing an example.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
OUT = ROOT / "docs" / "images"
SYNTHETIC = ROOT / "examples" / "assets" / "synthetic"
SCAN = ROOT / "examples" / "assets" / "synthetic_scan"

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import ListedColormap, to_rgb  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection  # noqa: E402

import pyshape  # noqa: E402
from util_meshes import make_cube, make_ellipsoid, make_icosahedron, make_uv_sphere  # noqa: E402

# The palette and text inks of tools/make_figures.py (reference palette of the dataviz
# method, light surface), with a fourth categorical slot for the fourth grain.
BLUE, ORANGE, AQUA, PLUM = "#257de0", "#f47230", "#00b894", "#b4489a"
INK, INK2, GRID, FILL = "#191919", "#666666", "#e3e3e3", "#d9d9d9"
DPI = 150
LIGHT = np.array([-0.4, -0.6, 0.7]) / np.linalg.norm([-0.4, -0.6, 0.7])
plt.rcParams.update({
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
})

# Grain colours of the scan pictures: label -> colour (4 is the oxide, an ignore class).
GRAIN_COLOURS = {1: BLUE, 2: AQUA, 3: ORANGE, 4: PLUM}
#: Grey-level classes of examples 06 and 07.
CLASSES = [pyshape.GreyClass("light", 17501, 32000),
           pyshape.GreyClass("heavy", 32001, 50000),
           pyshape.GreyClass("oxide", 50001, 65535, role="ignore"),
           pyshape.GreyClass("wall", 13000, 17000, role="ignore")]
SETTINGS = dict(voxel_size=6.2, smooth_sigma=1.0, min_region=27, split="watershed", h=2,
                min_voxels=50)


def save(fig, name: str) -> None:
    path = OUT / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KiB)")


def slice_segments(nodes, faces, z0: float):
    """Segments where the plane z = z0 cuts the triangles (as in tools/make_figures.py)."""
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


def mesh(name: str):
    return pyshape.load_stl(SYNTHETIC / f"{name}.stl")


# --------------------------------------------------------------------------- 3D drawing
def axes3d(fig, *position):
    ax = fig.add_subplot(*position, projection="3d", computed_zorder=False)
    ax.set_axis_off()
    ax.view_init(elev=22, azim=-58)
    ax.set_proj_type("ortho")
    return ax


def draw_mesh(ax, nodes, faces, colour=BLUE, alpha=1.0, two_sided=False, zorder=1):
    """Flat-shaded triangles, lit from the upper left front."""
    tri = nodes[faces]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-300)
    light = normals @ LIGHT
    light = np.abs(light) if two_sided else np.clip(light, 0, None)
    shade = 0.45 + 0.55 * light
    rgb = np.clip(np.array(to_rgb(colour))[None, :] * shade[:, None] + 0.12 * (1 - shade[:, None]),
                  0, 1)
    rgba = np.c_[rgb, np.full(len(rgb), alpha)]
    # Edges in the face colour close the hairline gaps between antialiased triangles.
    edges = rgba if alpha == 1 else "none"
    ax.add_collection3d(Poly3DCollection(tri, facecolors=rgba, edgecolors=edges, linewidths=0.3,
                                         zorder=zorder))


def fit_view(ax, points, pad: float = 0.02):
    lo, hi = points.min(axis=0), points.max(axis=0)
    centre, half = (lo + hi) / 2, (hi - lo).max() / 2 * (1 + pad)
    for setter, c in zip((ax.set_xlim, ax.set_ylim, ax.set_zlim), centre):
        setter(c - half, c + half)
    ax.set_box_aspect((1, 1, 1))


def box_corners(box):
    spans = np.array([box.short, box.intermediate, box.long]) / 2
    signs = np.array([[i, j, k] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)])
    return box.center + (signs * spans) @ np.asarray(box.directions)


def draw_box(ax, corners, colour, style="-", width=1.4, label=None):
    """The 12 edges of a box whose 8 corners are ordered as in box_corners."""
    edges = [(a, b) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    ax.add_collection3d(Line3DCollection([corners[[a, b]] for a, b in edges], colors=colour,
                                         linewidths=width, linestyles=style, zorder=5,
                                         label=label))


def aabb_corners(nodes):
    lo, hi = nodes.min(axis=0), nodes.max(axis=0)
    return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                     for z in (lo[2], hi[2])])


def outer_shell(nodes, faces):
    """True for the triangles of the outer shell: the connected surface of widest extent."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    edges = np.r_[faces[:, [0, 1]], faces[:, [1, 2]]]
    graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(len(nodes),) * 2)
    shell = connected_components(graph, directed=False)[1][faces[:, 0]]
    extent = {k: np.ptp(nodes[faces[shell == k]].reshape(-1, 3), axis=0).max() for k in set(shell)}
    return shell == max(extent, key=extent.get)


def half(nodes, faces, axis: int = 1, at: float = 0.0):
    """The triangles on the far side of a cutting plane, to see inside nested shells."""
    return faces[nodes[faces].mean(axis=1)[:, axis] > at]


# --------------------------------------------------------------------------- particles
def figure_single_particle() -> None:
    nodes, faces = mesh("rough_particle")
    box = pyshape.pca_box(nodes)
    fig = plt.figure(figsize=(3.6, 3.0))
    ax = axes3d(fig, 111)
    draw_mesh(ax, nodes, faces)
    corners = box_corners(box)
    draw_box(ax, corners, ORANGE, width=1.2)
    fit_view(ax, corners)
    ax.text2D(0.0, 0.02, f"rough_particle.stl and its PCA box\n"
              f"S × I × L = {box.short:.2f} × {box.intermediate:.2f} × {box.long:.2f} mm",
              transform=ax.transAxes, fontsize=8, color=INK2)
    save(fig, "gallery-01-single-particle.png")


def figure_units_and_boxes() -> None:
    nodes, faces = mesh("cuboid_4_2_1")
    a, b = np.radians(30), np.radians(40)  # the turn of example 02
    turn_z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    turn_x = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    nodes = nodes @ (turn_x @ turn_z).T
    fig = plt.figure(figsize=(3.6, 3.0))
    ax = axes3d(fig, 111)
    draw_mesh(ax, nodes, faces)
    draw_box(ax, box_corners(pyshape.min_volume_box(nodes)), INK, width=1.0)
    aabb = aabb_corners(nodes)
    draw_box(ax, aabb, ORANGE, style=(0, (4, 2)), width=1.2)
    fit_view(ax, aabb)
    handles = [plt.Line2D([], [], color=INK, linewidth=1,
                          label="PCA and minimum boxes: 1 × 2 × 4"),
               plt.Line2D([], [], color=ORANGE, linestyle=(0, (4, 2)), linewidth=1.2,
                          label="axis-aligned box (aabb): larger")]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, -0.04), fontsize=8)
    save(fig, "gallery-02-units-and-boxes.png")


BATCH = ["sphere", "ellipsoid_3_2_1", "cuboid_4_2_1", "cube_subdivided",
         "regular_tetrahedron", "torus_3_1", "rough_particle", "open_ellipsoid"]


def particle_grid(names, columns, name, size=1.25, cut=(), open_=()):
    rows = -(-len(names) // columns)
    fig = plt.figure(figsize=(columns * size, rows * (size + 0.25)))
    for k, stem in enumerate(names):
        ax = axes3d(fig, rows, columns, k + 1)
        if stem == "regular_tetrahedron":
            ax.view_init(elev=20, azim=30)  # a vertex towards the viewer
        nodes, faces = mesh(stem)
        if stem in cut:  # nested shells: show the far half, outer shell blue, inner orange
            kept = half(nodes, faces)
            inner = ~outer_shell(nodes, kept)
            draw_mesh(ax, nodes, kept[~inner], two_sided=True)
            draw_mesh(ax, nodes, kept[inner], ORANGE, two_sided=True)
        else:
            draw_mesh(ax, nodes, faces, two_sided=stem in open_)
        fit_view(ax, nodes, pad=0.1 if stem == "regular_tetrahedron" else -0.08)
        title = stem.replace("_", " ")
        if len(title) > 18:  # two lines: the words split near the middle
            words = title.split()
            cut_at = min(range(1, len(words)),
                         key=lambda i: abs(len(" ".join(words[:i])) - len(title) / 2))
            title = " ".join(words[:cut_at]) + "\n" + " ".join(words[cut_at:])
        ax.text2D(0.5, 0.0, title, transform=ax.transAxes, ha="center", va="top", fontsize=7)
    fig.subplots_adjust(wspace=0, hspace=0.15)
    save(fig, name)


def figure_batch() -> None:
    particle_grid(BATCH, 4, "gallery-03-batch-folder.png", open_={"open_ellipsoid"})


def figure_cavities() -> None:
    from scipy.spatial import ConvexHull

    fig = plt.figure(figsize=(6.6, 2.4))
    ax = axes3d(fig, 1, 3, 1)
    nodes, faces = mesh("hollow_sphere")
    kept = half(nodes, faces)
    inner = ~outer_shell(nodes, kept)
    draw_mesh(ax, nodes, kept[~inner], two_sided=True)
    draw_mesh(ax, nodes, kept[inner], ORANGE, two_sided=True)
    fit_view(ax, nodes, pad=-0.05)
    ax.text2D(0.5, 0.0, "hollow_sphere, cut open:\nthe cavity (orange) filled or kept",
              transform=ax.transAxes, ha="center", va="top", fontsize=8)

    nodes, faces = mesh("torus_3_1")
    ax = axes3d(fig, 1, 3, 2)
    draw_mesh(ax, nodes, faces)
    fit_view(ax, nodes, pad=-0.1)
    ax.text2D(0.5, 0.0, "torus_3_1", transform=ax.transAxes, ha="center", va="top", fontsize=8)

    # The convex hull, cut through the axis of the torus: a 3D view of its long thin
    # triangles draws badly, a section shows the material the hull adds.
    ax = fig.add_subplot(1, 3, 3)
    hull = ConvexHull(nodes).simplices
    swap = nodes[:, [0, 2, 1]]  # cut by the plane y = 0, drawn as (x, z)
    for shown, colour, style, text in ((faces, BLUE, "-", "torus"),
                                       (hull, ORANGE, (0, (4, 2)), "convex hull")):
        ax.add_collection(LineCollection(slice_segments(swap, shown, 0.0), colors=colour,
                                         linewidths=1.6, linestyles=style))
        ax.plot([], [], color=colour, linestyle=style, linewidth=1.6, label=text)
    ax.set_xlim(-4.3, 4.3)
    ax.set_ylim(-1.6, 1.6)
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.05), ncol=2, fontsize=7)
    ax.set_title("cut through the axis: convexity\n0.651 (torus), 1 (hull)", fontsize=8, y=1.05)
    fig.subplots_adjust(wspace=0)
    save(fig, "gallery-04-cavities-and-convex-hull.png")


def figure_shapes() -> None:
    shapes = {"cube": make_cube(1.0), "icosahedron": make_icosahedron(1.0),
              "uv_sphere": make_uv_sphere(1.0, stacks=12, slices=24),
              "ellipsoid": make_ellipsoid(1, 2, 3, stacks=12, slices=24)}
    fig = plt.figure(figsize=(6.4, 1.9))
    for k, (name, (nodes, faces)) in enumerate(shapes.items()):
        nodes, faces = np.asarray(nodes, float), np.asarray(faces)
        ax = axes3d(fig, 1, 4, k + 1)
        draw_mesh(ax, nodes, faces, two_sided=True)
        fit_view(ax, nodes, pad=0.1)
        C, F, E, *_ = pyshape.surface_orientation_tensor(nodes, faces)
        ax.text2D(0.5, 0.0, f"{name}\nC {C:.2f}, F {F:.2f}, E {E:.2f}", transform=ax.transAxes,
                  ha="center", va="top", fontsize=7)
    fig.subplots_adjust(wspace=0)
    save(fig, "gallery-shapes.png")


def figure_form_metrics() -> None:
    """The 1 × 2 × 4 box of form_metrics_demo.py, with S, I, L marked."""
    S, I, L = 1.0, 2.0, 4.0
    signs = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], float)
    corners = signs * [L, I, S]
    quads = [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
    faces = np.array([[q[0], q[1], q[2]] for q in quads] + [[q[0], q[2], q[3]] for q in quads])
    fig = plt.figure(figsize=(3.6, 2.6))
    ax = axes3d(fig, 111)
    draw_mesh(ax, corners, faces, two_sided=True)
    draw_box(ax, corners, INK2, width=0.6)
    for text, at in (("L = 4", (L / 2, -0.5, -0.1)), ("I = 2", (L + 0.5, I / 2, -0.1)),
                     ("S = 1", (-0.45, -0.3, S / 2))):
        ax.text(*at, text, fontsize=8, color=INK, ha="center", zorder=10)
    fit_view(ax, corners, pad=0.05)
    ax.text2D(0.0, 0.03, "Krumbein sphericity (S I / L²)^(1/3) = 0.5", transform=ax.transAxes,
              fontsize=8, color=INK2)
    save(fig, "gallery-form-metrics.png")


def figure_tetrahedron() -> None:
    nodes, faces = pyshape.load_stl(ROOT / "examples" / "assets" / "Tetrahedron_ascii.stl")
    fig = plt.figure(figsize=(3.0, 2.8))
    ax = axes3d(fig, 111)
    ax.view_init(elev=20, azim=-35)
    draw_mesh(ax, nodes, faces, alpha=0.75)
    tri = nodes[faces]
    centres = tri.mean(axis=1)
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    ax.quiver(*centres.T, *(0.35 * normals).T, color=ORANGE, linewidth=1.4, zorder=6)
    fit_view(ax, np.vstack([nodes, centres + 0.35 * normals]))
    ax.text2D(0.0, 0.02, "Tetrahedron_ascii.stl: face normals,\n"
              "which the orientation tensor averages", transform=ax.transAxes, fontsize=8,
              color=INK2)
    save(fig, "gallery-stl-area-and-orientation.png")


def figure_synthetic_assets() -> None:
    names = sorted(p.stem for p in SYNTHETIC.glob("*.stl"))
    particle_grid(names, 5, "gallery-assets-synthetic.png", size=1.2,
                  cut={"hollow_sphere", "sphere_with_two_cavities", "nested_island",
                       "cube_with_spherical_void"},
                  open_={"open_ellipsoid", "sphere_with_gaps"})


# --------------------------------------------------------------------------- scan
def scan_volume():
    return pyshape.load_scan(SCAN / "scan_slices")


def label_image(ax, labels, colours):
    """Labels as colours over white; 0 is white."""
    top = max(colours)
    cmap = ListedColormap(["white"] + [colours.get(k, FILL) for k in range(1, top + 1)])
    ax.imshow(labels, cmap=cmap, vmin=0, vmax=top, origin="lower", interpolation="nearest")


def slice_axes(ax, xlabel="y (voxels)", ylabel="z (voxels)"):
    ax.set_xlabel(xlabel, fontsize=8)
    ax.set_ylabel(ylabel, fontsize=8)
    ax.tick_params(labelsize=7)


def figure_labelled_image() -> None:
    labels = np.load(SCAN / "labels.npy")
    fig, ax = plt.subplots(figsize=(3.4, 2.9))
    label_image(ax, labels[:, :, 40], GRAIN_COLOURS)
    for k, colour in GRAIN_COLOURS.items():
        z, y = np.argwhere(labels[:, :, 40] == k).mean(axis=0)
        ax.text(y, z, str(k), ha="center", va="center", color="white", fontsize=9,
                fontweight="bold")
    ax.add_patch(Rectangle((-0.5, -0.5), labels.shape[1], labels.shape[0], fill=False,
                           edgecolor=INK2, linewidth=0.8))
    slice_axes(ax)
    ax.set_title("labels.npy, slice x = 40: grains 1 to 4", loc="left", fontsize=8)
    save(fig, "gallery-05-labelled-image.png")


def figure_segment(volume) -> None:
    segmentation = pyshape.segment_volume(volume, CLASSES, **SETTINGS)
    colours = {label: (BLUE if name == "light" else ORANGE)
               for label, name in segmentation.label_classes.items()}
    fig, axes = plt.subplots(1, 2, figsize=(5.6, 2.6), sharey=True)
    axes[0].imshow(volume[:, :, 40], cmap="gray", origin="lower", vmin=2000, vmax=62000)
    axes[0].set_title("scan, slice x = 40", loc="left", fontsize=8)
    label_image(axes[1], segmentation.labels[:, :, 40], colours)
    if segmentation.ignored is not None:  # the oxide, here (the wall is not in this slice)
        ignored = np.asarray(segmentation.ignored[:, :, 40], bool)
        mask = np.ma.masked_where(~ignored, np.ones(ignored.shape))
        axes[1].imshow(mask, cmap=ListedColormap([FILL]), origin="lower", interpolation="nearest")
    axes[1].set_title("segmented grains", loc="left", fontsize=8)
    for ax in axes:
        slice_axes(ax, ylabel="z (voxels)" if ax is axes[0] else "")
    axes[1].legend(handles=[Patch(color=BLUE, label="light"), Patch(color=ORANGE, label="heavy"),
                            Patch(color=FILL, label="ignored (oxide)")],
                   loc="upper left", bbox_to_anchor=(1.0, 1.0), fontsize=7)
    save(fig, "gallery-06-segment-a-scan.png")


def figure_blocks(volume) -> None:
    import re

    source = pyshape.VolumeSource(SCAN / "scan_slices")
    segmentation = pyshape.segment_source(source, CLASSES, memory=20e6, **SETTINGS)
    plan = segmentation.settings["parallel"]
    print(f"  blocks of example 07: {plan['text']}")
    # The plan gives the number of blocks and the largest block with its margins: the axis
    # along which that block is shorter than the scan is the one cut into blocks.
    found = re.search(r"of ([\d ×]+) voxels", plan["text"])
    largest = [int(n) for n in found.group(1).split(" × ")]
    cut = [axis for axis, (n, m) in enumerate(zip(volume.shape, largest)) if m < n]
    assert len(cut) == 1, plan
    axis = cut[0]
    core = -(-volume.shape[axis] // plan["blocks"])  # blocks of equal core, as plan_blocks
    seams = [k * core for k in range(1, plan["blocks"])]
    z = 52
    colours = {label: (BLUE if name == "light" else ORANGE)
               for label, name in segmentation.label_classes.items()}
    fig, ax = plt.subplots(figsize=(3.6, 2.9))
    ax.imshow(volume[z], cmap="gray", origin="lower", vmin=2000, vmax=62000)
    labels = np.ma.masked_equal(segmentation.labels[z], 0)
    top = max(colours)
    ax.imshow(labels, cmap=ListedColormap([colours.get(k, FILL) for k in range(1, top + 1)]),
              vmin=1, vmax=top, origin="lower", alpha=0.6, interpolation="nearest")
    for seam in seams:
        line = ax.axvline if axis == 2 else ax.axhline
        line(seam - 0.5, color=AQUA, linewidth=1.6, linestyle=(0, (4, 2)))
    slice_axes(ax, xlabel="x (voxels)", ylabel="y (voxels)")
    ax.set_title(f"slice z = {z}: light and heavy grains,\n{plan['blocks']} blocks "
                 "(seam dashed), wall at x ≥ 100", loc="left", fontsize=8)
    save(fig, "gallery-07-whole-scan-in-blocks.png")


def figure_scan_assets(volume) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.5), gridspec_kw={"width_ratios": [1, 1.2, 1.3]})
    axes[0].imshow(volume[:, :, 40], cmap="gray", origin="lower", vmin=2000, vmax=62000)
    axes[0].set_title("slice x = 40 (z, y)", loc="left", fontsize=8)
    slice_axes(axes[0])
    axes[1].imshow(volume[52], cmap="gray", origin="lower", vmin=2000, vmax=62000)
    axes[1].set_title("slice z = 52 (y, x)", loc="left", fontsize=8)
    slice_axes(axes[1], xlabel="x (voxels)", ylabel="y (voxels)")
    ax = axes[2]
    bins = np.arange(0, 66001, 500)
    ax.hist(volume.ravel(), bins=bins, color=INK2, log=True)
    for cls, colour in zip(CLASSES, (BLUE, ORANGE, PLUM, AQUA)):
        ax.axvspan(cls.low, min(cls.high, 66000), color=colour, alpha=0.18, linewidth=0)
        ax.text((cls.low + min(cls.high, 66000)) / 2, 1.02, cls.name, color=colour, fontsize=7,
                ha="center", transform=ax.get_xaxis_transform())
    ax.set_xlim(0, 66000)
    ax.set_xlabel("grey level", fontsize=8)
    ax.set_ylabel("voxels", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:g}k"))
    fig.tight_layout(w_pad=1.0)
    save(fig, "gallery-assets-scan.png")


# --------------------------------------------------------------------------- results
def figure_results_in_code() -> None:
    """D10, D50, D90 by number and by volume of the 10 particles kept in example 08."""
    batch = pyshape.analyze_folder(SYNTHETIC, units="mm", output_units="mm", write_csv=False)
    volumes = np.array([item.result.values["volume"] for item in batch.succeeded
                        if item.result.values["volume"] is not None
                        and item.result.values["convexity"] >= 0.95])
    order = np.argsort(volumes)
    volumes = volumes[order]
    diameters = (6 * volumes / np.pi) ** (1 / 3)
    n = len(diameters)
    by_number = (np.arange(n) + 0.5) / n
    by_volume = (np.cumsum(volumes) - volumes / 2) / volumes.sum()
    fig, ax = plt.subplots(figsize=(3.8, 2.7))
    for fraction, colour, label in ((by_number, BLUE, "by number"),
                                    (by_volume, ORANGE, "by volume")):
        ax.plot(diameters, fraction, "-o", color=colour, markersize=3.5, linewidth=1.5, label=label)
    d50n = np.percentile(diameters, 50)
    d50v = np.interp(0.5, by_volume, diameters)
    for d, colour in ((d50n, BLUE), (d50v, ORANGE)):
        ax.plot([d, d], [0, 0.5], color=colour, linewidth=0.8, linestyle=(0, (3, 2)))
    ax.axhline(0.5, color=GRID, linewidth=0.8, zorder=0)
    ax.text(d50n, 0.03, f" D50 {d50n:.2f}", color=BLUE, fontsize=7)
    ax.text(d50v, 0.03, f" D50 {d50v:.2f}", color=ORANGE, fontsize=7)
    ax.set_ylim(0, 1)
    ax.set_xlabel("equivalent diameter (mm)")
    ax.set_ylabel("cumulative fraction")
    ax.legend(loc="upper left", fontsize=8)
    ax.set_title(f"{n} nearly convex synthetic particles", loc="left", fontsize=8)
    save(fig, "gallery-08-results-in-code.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    figure_single_particle()
    figure_units_and_boxes()
    figure_batch()
    figure_cavities()
    figure_labelled_image()
    volume = scan_volume()
    figure_segment(volume)
    figure_blocks(volume)
    figure_results_in_code()
    figure_shapes()
    figure_form_metrics()
    figure_tetrahedron()
    figure_synthetic_assets()
    figure_scan_assets(volume)


if __name__ == "__main__":
    main()
