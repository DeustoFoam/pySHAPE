"""Analyse the grains of a labelled 3D image, and save each grain as STL.

A labelled image is what segmentation programs (spam, 3D Slicer, Fiji/
MorphoLibJ, Avizo, ...) produce: an integer per voxel, 0 for the background
and 1, 2, 3, ... for the grains.

Data:     examples/assets/synthetic_scan/labels.npy (4 spheres of known radius)
Needs:    pip install "pyshape-particles[voxel]"  (scikit-image, tifffile, SciPy)
Run:      python examples/05_labelled_image.py
Output:   one line per grain, with its volume against the exact sphere, e.g.
              label  voxels  across  volume [µm³]  exact [µm³]  Wadell
                  1   14147    30.0      3.36e+06     3.37e+06    0.92
          and grain_0001.stl ... grain_0004.stl in examples/output/05_labelled_image
"""
from pathlib import Path

import numpy as np

import pyshape

HERE = Path(__file__).resolve().parent
LABELS = HERE / "assets" / "synthetic_scan" / "labels.npy"
OUTPUT = HERE / "output" / "05_labelled_image"
VOXEL_SIZE = 6.2                                 # µm; never read from the file
RADII = {1: 15, 2: 14, 3: 13, 4: 9}              # voxels, from the README of the data

# 1. Read the image (.npy, a TIFF file, or a folder of TIFF slices). The
#    array is indexed (z, y, x). The voxel size must be given: files and
#    scanners often disagree, so it is never taken from the metadata.
image = pyshape.load_labels(LABELS, voxel_size=VOXEL_SIZE)
print(f"{LABELS.name}: {image.labels.shape} voxels (z, y, x), "
      f"labels {np.unique(image.labels)[1:].tolist()}")

# 2. Mesh every grain (marching cubes) and analyse it like any particle.
#    Options as for one particle (units, axes, ...), plus: min_voxels skips
#    tiny grains; exclude_border skips grains cut by the edge of the image;
#    stl_dir saves each mesh.
grains = pyshape.analyze_labels(image, units="um", output_units="um",
                                min_voxels=50, stl_dir=OUTPUT)

# 3. Each GrainResult has the voxel count, its size in voxels across, whether
#    it touches the border, and `result`: the usual AnalysisResult.
print(f"\n{'label':>5s} {'voxels':>7s} {'across':>7s} {'volume [µm³]':>13s} "
      f"{'exact [µm³]':>12s} {'Wadell':>7s}")
for grain in grains:
    if not grain.ok:
        print(f"{grain.label:5d} skipped: {grain.skipped or grain.error}")
        continue
    v = grain.result.values
    exact = 4 / 3 * np.pi * (RADII[grain.label] * VOXEL_SIZE) ** 3
    print(f"{grain.label:5d} {grain.n_voxels:7d} {grain.voxels_across:7.1f} "
          f"{v['volume']:13.3g} {exact:12.3g} {v['sphericity_wadell']:7.2f}")

# The volumes are within 1 % of the exact ones. The Wadell sphericity of these
# perfect spheres comes out near 0.92, not 1: a surface made from voxels is
# terraced, so its area is several per cent too large at any resolution.
print(f"\nSTL files in {OUTPUT}")
