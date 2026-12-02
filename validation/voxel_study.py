"""Validation of voxel meshing (issue #43): error of the descriptors against resolution.

Each synthetic particle of ``examples/assets/synthetic`` is scaled to a given
number of voxels across (equivalent diameter, as ``GrainResult.voxels_across``),
rotated at random, shifted by a random sub-voxel offset and voxelised exactly
(voxel centres inside the closed surface). The mask is then meshed as pySHAPE
meshes a grain (``pyshape.mesh_label``) and analysed; the results are compared
with those of the original mesh at the same scale.

Outputs, in ``validation/results/``:

* ``voxel_resolution.csv``: one row per particle, size, repeat and meshing
  method, with the error of each descriptor (relative for volume, area and
  lengths; absolute for sphericities, convexity and C, F, E) and whether the
  form class matches;
* ``voxel_resolution_summary.csv``: per particle, size and method, the mean,
  standard deviation and maximum absolute value of each error, and the share
  of repeats with the right form class;
* ``voxel_min_across.json``: the smallest size from which every particle meets
  the tolerances of :data:`TOLERANCES` (the basis of ``MIN_VOXELS_ACROSS``).

Usage::

    python validation/voxel_study.py                     # full study
    python validation/voxel_study.py --repeats 2 --sizes 10 20 --particles sphere

Needs the ``voxel`` and ``analysis`` extras.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pyshape  # noqa: E402
from pyshape.form import form_class  # noqa: E402

SYNTHETIC = ROOT / "examples" / "assets" / "synthetic"
RESULTS = Path(__file__).resolve().parent / "results"
PARTICLES = ("sphere", "ellipsoid_3_2_1", "cuboid_4_2_1", "rough_particle")
SIZES = (10, 15, 20, 30, 40, 50, 70, 100)
MARGIN = 3  # empty voxels around the particle

#: Descriptors compared: relative errors (value / reference - 1) for volume, area
#: and lengths; absolute differences (value - reference) for the dimensionless
#: indices of ABSOLUTE, which lie in [0, 1] and can be 0 (F and E of a sphere).
DESCRIPTORS = (
    "volume", "surface_area", "sphericity_wadell", "convexity", "sphericity_krumbein",
    "orientation_C", "orientation_F", "orientation_E", "axis_S", "axis_I", "axis_L",
    "box_S", "box_I", "box_L",
)
ABSOLUTE = {"sphericity_wadell", "convexity", "sphericity_krumbein",
            "orientation_C", "orientation_F", "orientation_E"}
#: Tolerances (absolute relative error, worst repeat) behind MIN_VOXELS_ACROSS:
#: the size of the grain, not the terracing, must stop limiting these. The
#: surface-based descriptors (area, Wadell sphericity, orientation tensor) have
#: a bias that does not vanish with resolution and are reported separately.
TOLERANCES = {"volume": 0.02, "axis_S": 0.05, "axis_I": 0.05, "axis_L": 0.05,
              "box_S": 0.05, "box_I": 0.05, "box_L": 0.05}


# --- Exact voxelisation ------------------------------------------------------------

def occupancy(nodes: np.ndarray, faces: np.ndarray, shape: tuple[int, int, int],
              supersample: int = 1) -> np.ndarray:
    """Fraction of each voxel inside a closed mesh, as an array indexed (z, y, x).

    Voxel (k, j, i) spans [i, i+1] x [j, j+1] x [k, k+1] in mesh coordinates
    (x, y, z). Each voxel is sampled at ``supersample``^3 points; a point is
    inside when a ray from it along +z crosses the surface an odd number of
    times, counted column by column. ``supersample=1`` gives the mask of voxel
    centres.
    """
    s = supersample
    nz, ny, nx = (n * s for n in shape)
    crossings = np.zeros((nx, ny, nz + 1), dtype=np.uint8)  # only the parity matters
    tri = nodes[faces] * s - 0.5  # fine-grid index coordinates of the corners
    for (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) in tri:
        det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(det) < 1e-14:
            continue  # parallel to z: no column crosses it
        i0, i1 = math.ceil(min(x0, x1, x2)), math.floor(max(x0, x1, x2))
        j0, j1 = math.ceil(min(y0, y1, y2)), math.floor(max(y0, y1, y2))
        if i1 < i0 or j1 < j0:
            continue
        px, py = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1), indexing="ij")
        l0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / det
        l1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / det
        l2 = 1.0 - l0 - l1
        hit = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
        if not hit.any():
            continue
        z = l0[hit] * z0 + l1[hit] * z1 + l2[hit] * z2
        k = np.clip(np.ceil(z), 0, nz).astype(np.intp)  # first sample above the crossing
        np.add.at(crossings, (px[hit], py[hit], k), 1)
    inside = np.cumsum(crossings, axis=2, dtype=np.uint8)[:, :, :nz] & 1
    del crossings
    inside = inside.transpose(2, 1, 0)  # (x, y, z) -> (z, y, x)
    if s == 1:
        return inside.astype(np.float32)
    return inside.reshape(nz // s, s, ny // s, s, nx // s, s).mean(axis=(1, 3, 5),
                                                                    dtype=np.float32)


def random_rotation(rng: np.random.Generator) -> np.ndarray:
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q *= np.sign(np.diag(r))
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    return q


def place(nodes: np.ndarray, across: float, volume: float, rotation: np.ndarray,
          offset: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int]]:
    """Scale to ``across`` voxels (equivalent diameter), rotate, shift into a grid."""
    scale = across / (6 * volume / math.pi) ** (1 / 3)
    placed = (nodes - nodes.mean(axis=0)) @ rotation.T * scale
    placed += MARGIN + offset - placed.min(axis=0)
    extent = np.ceil(placed.max(axis=0) + MARGIN).astype(int)  # (x, y, z)
    return placed, (int(extent[2]), int(extent[1]), int(extent[0]))


# --- Meshing methods ---------------------------------------------------------------

def mesh_mask(mask: np.ndarray, grey: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """pySHAPE's default meshing: marching cubes of the mask at level 0.5."""
    return pyshape.mesh_label(mask > 0.5, (1.0, 1.0, 1.0))


def mesh_blur(mask: np.ndarray, grey: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``meshing="blur"``: the mask blurred by a Gaussian of BLUR_SIGMA voxels."""
    return pyshape.mesh_label(mask > 0.5, (1.0, 1.0, 1.0), blur=BLUR_SIGMA)


def mesh_grey(mask: np.ndarray, grey: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``meshing="grey"`` on an ideal scan: the fraction of each voxel inside the
    particle (no blur, no noise), meshed at level 0.5 within one voxel of the mask."""
    from scipy import ndimage

    allowed = ndimage.binary_dilation(mask > 0.5)
    return pyshape.mesh_grey(grey, 0.5, (1.0, 1.0, 1.0), allowed=allowed, contrast=0.5)


from pyshape.voxel import BLUR_SIGMA  # noqa: E402

#: Meshing methods compared: name -> (mesh function, Taubin passes before the
#: analysis). Each function takes the voxel mask and the ideal grey image
#: (occupancy fraction) and returns a mesh in voxel units.
METHODS = {
    "mask": (mesh_mask, 0),
    "blur": (mesh_blur, 0),
    "grey": (mesh_grey, 0),
    "mask_taubin10": (mesh_mask, 10),
    "mask_taubin20": (mesh_mask, 20),
    "grey_taubin10": (mesh_grey, 10),
}
#: Methods that need the grey image (computed with supersampling, slower).
NEEDS_GREY = {"grey", "grey_taubin10"}


# --- Descriptors -------------------------------------------------------------------

def describe(nodes: np.ndarray, faces: np.ndarray, smoothing: int = 0) -> dict:
    if smoothing:
        nodes = pyshape.taubin_smooth(nodes, faces, smoothing)
    result = pyshape.analyze_mesh(nodes, faces)
    values = {k: result.values[k] for k in DESCRIPTORS if k in result.values}
    box = pyshape.min_volume_box(nodes)
    values.update(box_S=box.short, box_I=box.intermediate, box_L=box.long)
    values["class_pca"] = result.form_class
    values["class_box"] = form_class(box.short, box.intermediate, box.long)
    missing = [m for m in result.metrics if m.key in DESCRIPTORS and m.value is None]
    values["failed"] = "; ".join(dict.fromkeys(
        [f"{m.key}: {m.error}" for m in missing[:1]] + result.warnings[:1]))
    return values


def run_case(name, across, repeat, methods, seed=43):
    """Rows of one particle, size and repeat; the case's random rotation and offset
    depend only on these, so results do not depend on the number of processes."""
    rng = np.random.default_rng([seed, PARTICLES.index(name), across, repeat])
    geometry = pyshape.load_geometry(SYNTHETIC / f"{name}.stl")
    nodes0, faces0 = geometry.nodes, geometry.faces
    volume0 = pyshape.analyze_mesh(nodes0, faces0).values["volume"]
    nodes, shape = place(nodes0, across, volume0, random_rotation(rng), rng.uniform(0, 1, 3))
    reference = describe(nodes, faces0)
    mask = occupancy(nodes, faces0, shape)
    grey = occupancy(nodes, faces0, shape, supersample=4) if NEEDS_GREY & set(methods) else None
    rows = []
    for method in methods:
        start = time.perf_counter()
        function, smoothing = METHODS[method]
        mesh = function(mask, grey)
        values = describe(*mesh, smoothing)
        row = {"particle": name, "voxels_across": across, "repeat": repeat,
               "method": method, "n_voxels": int(mask.sum()), "n_faces": int(len(mesh[1])),
               "seconds": round(time.perf_counter() - start, 3)}
        for key in DESCRIPTORS:
            value = values.get(key)
            row[f"{key}_error"] = (math.nan if value is None else value - reference[key]
                                   if key in ABSOLUTE else value / reference[key] - 1)
        row["class_pca_ok"] = values["class_pca"] == reference["class_pca"]
        row["class_box_ok"] = values["class_box"] == reference["class_box"]
        row["failed"] = values["failed"] if any(values.get(k) is None for k in DESCRIPTORS) else ""
        rows.append(row)
    return rows


def run(particles, sizes, repeats, methods, workers=1):
    cases = [(name, across, repeat) for name in particles for across in sizes
             for repeat in range(repeats)]
    results = {}
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor, as_completed

        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(run_case, *case, methods): case for case in cases}
            for done, future in enumerate(as_completed(futures), 1):
                results[futures[future]] = future.result()
                print(f"[{done}/{len(cases)}] {futures[future]}", flush=True)
    else:
        for done, case in enumerate(cases, 1):
            results[case] = run_case(*case, methods)
            print(f"[{done}/{len(cases)}] {case}", flush=True)
    return [row for case in cases for row in results[case]]


def summarise(rows):
    groups: dict[tuple, list] = {}
    for row in rows:
        groups.setdefault((row["particle"], row["voxels_across"], row["method"]), []).append(row)
    summary = []
    for (particle, across, method), group in groups.items():
        entry = {"particle": particle, "voxels_across": across, "method": method,
                 "repeats": len(group), "failed": sum(1 for r in group if r["failed"])}
        for key in DESCRIPTORS:
            errors = np.array([r[f"{key}_error"] for r in group], dtype=float)
            errors = errors[np.isfinite(errors)]
            entry[f"{key}_mean"] = float(errors.mean()) if errors.size else math.nan
            entry[f"{key}_sd"] = float(errors.std(ddof=1)) if errors.size > 1 else 0.0
            entry[f"{key}_maxabs"] = float(np.abs(errors).max()) if errors.size else math.nan
        entry["class_pca_ok"] = float(np.mean([r["class_pca_ok"] for r in group]))
        entry["class_box_ok"] = float(np.mean([r["class_box_ok"] for r in group]))
        summary.append(entry)
    return summary


def min_across(summary, method="mask"):
    """Smallest size from which every particle meets TOLERANCES at all larger sizes."""
    entries = [e for e in summary if e["method"] == method]
    sizes = sorted({e["voxels_across"] for e in entries})
    passing = {}
    for size in sizes:
        passing[size] = all(not e["failed"] and e[f"{key}_maxabs"] <= tol
                            for e in entries if e["voxels_across"] == size
                            for key, tol in TOLERANCES.items())
    for size in sizes:
        if all(passing[s] for s in sizes if s >= size):
            return size, passing
    return None, passing


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in row.items()})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--particles", nargs="+", default=list(PARTICLES), choices=PARTICLES)
    parser.add_argument("--sizes", nargs="+", type=int, default=list(SIZES))
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--methods", nargs="+", default=list(METHODS), choices=list(METHODS),
                        help="meshing methods to compare (default: all)")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1),
                        help="processes (default: all cores but one)")
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    start = time.perf_counter()
    rows = run(args.particles, args.sizes, args.repeats, args.methods, args.workers)
    summary = summarise(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "voxel_resolution.csv", rows)
    write_csv(args.out / "voxel_resolution_summary.csv", summary)
    report = {"tolerances": TOLERANCES, "particles": args.particles, "sizes": args.sizes,
              "repeats": args.repeats, "pyshape": pyshape.__version__,
              "seconds": round(time.perf_counter() - start, 1)}
    for method in args.methods:
        size, passing = min_across(summary, method)
        report[method] = {"min_voxels_across": size, "passing": passing}
    (args.out / "voxel_min_across.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
