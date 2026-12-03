"""Validation of mesh reduction (issue #48): error of the descriptors against the face count.

Each particle is meshed finely, reduced with :func:`pyshape.simplify_mesh` to
a series of face counts, with and without the exact correction of volume,
centroid and inertia (``preserve``), and analysed. The results are compared
with those of the full mesh; this measures the error of the reduction alone.

Particles:

* ``sphere`` and ``ellipsoid_3_2_1``: geodesic meshes of 81 920 faces;
* ``bumpy_ellipsoid``: an ellipsoid 3:2:1 with smooth bumps (not an ellipsoid,
  so volume and inertia can be matched together), 81 920 faces;
* ``voxel_ellipsoid`` and ``voxel_rough``: the ellipsoid 3:2:1 and the rough
  particle of ``examples/assets/synthetic`` voxelised at 80 voxels across and
  meshed as pySHAPE meshes a grain of a scan (``mask``), the meshes that most
  need a reduction (skipped without scikit-image).

Outputs, in ``validation/results/``:

* ``simplify_faces.csv``: one row per particle, face count and correction,
  with the time of the reduction, its largest collapse error (over the
  equivalent diameter), the error left by the correction and the error of
  each descriptor (relative for volume, area and lengths; absolute for the
  sphericities, convexity and C, F, E), and whether the form class matches;
* ``simplify_min_faces.json``: for each correction, the smallest face count
  from which every particle meets :data:`TOLERANCES`.

Usage::

    python validation/simplify_study.py                 # full study, about 5 min
    python validation/simplify_study.py --particles sphere --faces 1000 200

Needs the ``analysis`` extra (and ``voxel`` for the voxel particles).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pyshape  # noqa: E402
from meshes import ellipsoid, icosphere  # noqa: E402
from pyshape.form import form_class  # noqa: E402
from voxel_study import ABSOLUTE, SYNTHETIC, occupancy, place, write_csv  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
PARTICLES = ("sphere", "ellipsoid_3_2_1", "bumpy_ellipsoid", "voxel_ellipsoid", "voxel_rough")
FACES = (50_000, 20_000, 10_000, 5_000, 2_000, 1_000, 500, 200)
CORRECTIONS = {"none": (), "volume_centroid_inertia": ("volume", "centroid", "inertia")}
VOXELS_ACROSS = 80
#: Tolerances (absolute relative error) for ``simplify_min_faces.json``: the
#: reduced mesh must keep the volume and the principal dimensions.
TOLERANCES = {"volume": 0.01, "axis_S": 0.02, "axis_I": 0.02, "axis_L": 0.02,
              "ellipsoid_S": 0.02, "ellipsoid_I": 0.02, "ellipsoid_L": 0.02}
#: Descriptors compared. The principal dimensions are those of the PCA box
#: (``axis_*``) and of the inertia-equivalent ellipsoid (``ellipsoid_*``); the
#: minimum-volume box is left out, as it takes minutes on the convex hull of
#: a fine smooth mesh (every vertex is on the hull).
DESCRIPTORS = (
    "volume", "surface_area", "sphericity_wadell", "convexity", "sphericity_krumbein",
    "orientation_C", "orientation_F", "orientation_E", "axis_S", "axis_I", "axis_L",
    "ellipsoid_S", "ellipsoid_I", "ellipsoid_L",
)


def describe(nodes: np.ndarray, faces: np.ndarray) -> dict:
    result = pyshape.analyze_mesh(nodes, faces)
    values = {k: result.values[k] for k in DESCRIPTORS if k in result.values}
    shape = pyshape.inertia_ellipsoid(nodes, faces)
    values.update(ellipsoid_S=shape.short, ellipsoid_I=shape.intermediate,
                  ellipsoid_L=shape.long)
    values["class_pca"] = result.form_class
    values["class_ellipsoid"] = form_class(shape.short, shape.intermediate, shape.long)
    return values


def particle_mesh(name: str) -> tuple[np.ndarray, np.ndarray]:
    """The full mesh of a particle (deterministic)."""
    if name == "sphere":
        return icosphere(6)
    if name == "ellipsoid_3_2_1":
        return ellipsoid((3.0, 2.0, 1.0), 6)
    if name == "bumpy_ellipsoid":
        nodes, faces = ellipsoid((3.0, 2.0, 1.0), 6)
        u = nodes / np.array([3.0, 2.0, 1.0])
        bumps = 1 + 0.08 * np.sin(5 * u[:, 0]) * np.cos(4 * u[:, 1]) + 0.05 * np.sin(7 * u[:, 2])
        return nodes * bumps[:, None], faces
    source = {"voxel_ellipsoid": "ellipsoid_3_2_1", "voxel_rough": "rough_particle"}[name]
    from pyshape.voxel import mesh_label

    geometry = pyshape.load_geometry(SYNTHETIC / f"{source}.stl")
    volume = pyshape.analyze_mesh(geometry.nodes, geometry.faces).values["volume"]
    nodes, shape = place(geometry.nodes, VOXELS_ACROSS, volume, np.eye(3),
                         np.array([0.31, 0.57, 0.12]))
    mask = occupancy(nodes, geometry.faces, shape) > 0.5
    return mesh_label(mask, 1.0)


def available(names):
    try:
        import skimage  # noqa: F401
    except ImportError:
        skipped = [n for n in names if n.startswith("voxel_")]
        if skipped:
            print(f"scikit-image not installed: skipping {', '.join(skipped)}")
        return [n for n in names if not n.startswith("voxel_")]
    return list(names)


def run_particle(name, faces_list):
    nodes, faces = particle_mesh(name)
    reference = describe(nodes, faces)
    size = (6 * reference["volume"] / math.pi) ** (1 / 3)
    rows = []
    for target in faces_list:
        if target >= len(faces):
            continue
        for correction, preserve in CORRECTIONS.items():
            start = time.perf_counter()
            out = pyshape.simplify_mesh(nodes, faces, target, preserve=preserve)
            seconds = time.perf_counter() - start
            values = describe(out.nodes, out.faces)
            row = {"particle": name, "faces_full": len(faces), "target": target,
                   "faces": out.faces_after, "correction": correction,
                   "seconds": round(seconds, 3), "rounds": out.rounds,
                   "collapse_error": out.max_collapse_error / size,
                   "preserved": " ".join(out.preserved),
                   "correction_left": out.correction_residual,
                   "correction_note": out.correction_note}
            for key in DESCRIPTORS:
                value = values.get(key)
                row[f"{key}_error"] = (math.nan if value is None else value - reference[key]
                                       if key in ABSOLUTE else value / reference[key] - 1)
            row["class_pca_ok"] = values["class_pca"] == reference["class_pca"]
            row["class_ellipsoid_ok"] = values["class_ellipsoid"] == reference["class_ellipsoid"]
            rows.append(row)
    print(f"{name}: {len(faces)} faces done", flush=True)
    return rows


def min_faces(rows, correction):
    """Smallest target from which every particle meets TOLERANCES at all larger targets."""
    entries = [r for r in rows if r["correction"] == correction]
    targets = sorted({r["target"] for r in entries})
    passing = {t: all(abs(r[f"{key}_error"]) <= tol for r in entries if r["target"] == t
                      for key, tol in TOLERANCES.items())
               for t in targets}
    for target in targets:
        if all(passing[t] for t in targets if t >= target):
            return target, passing
    return None, passing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--particles", nargs="+", default=list(PARTICLES), choices=PARTICLES)
    parser.add_argument("--faces", nargs="+", type=int, default=list(FACES))
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1),
                        help="processes, one particle each (default: all cores but one)")
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    names = available(args.particles)
    start = time.perf_counter()
    if args.workers > 1 and len(names) > 1:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=min(args.workers, len(names))) as pool:
            results = list(pool.map(run_particle, names, [args.faces] * len(names)))
    else:
        results = [run_particle(name, args.faces) for name in names]
    rows = [row for result in results for row in result]
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "simplify_faces.csv", rows)
    report = {"tolerances": TOLERANCES, "particles": names, "faces": args.faces,
              "pyshape": pyshape.__version__, "seconds": round(time.perf_counter() - start, 1)}
    for correction in CORRECTIONS:
        target, passing = min_faces(rows, correction)
        report[correction] = {"min_faces": target, "passing": passing}
    (args.out / "simplify_min_faces.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
