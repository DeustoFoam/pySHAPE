"""Segment a greyscale µCT scan by grey-level classes, check the grains, analyse them.

Data:     examples/assets/synthetic_scan/scan_slices (80 TIFF slices, 16-bit):
          two light and one heavy grain, a dense inclusion ("oxide") to leave
          out and a container wall; labels.npy holds the exact answer
Needs:    pip install "pyshape-particles[voxel]"  (scikit-image, tifffile, SciPy)
Run:      python examples/06_segment_a_scan.py
Output:   the counts (3 grains: 2 light, 1 heavy; the oxide dropped), how
          well each grain matches the exact one (overlap 0.97–0.99), then
          class, volume and sphericity of each grain. Each grain also prints a
          warning: it is only 26-30 voxels across, fewer than the 50 below which
          the plain voxel mesh may be off by more than 2 % in volume (the grains
          of this small scan are kept small on purpose; see docs/scans.md)
"""
from pathlib import Path

import numpy as np

import pyshape

HERE = Path(__file__).resolve().parent
SCAN = HERE / "assets" / "synthetic_scan" / "scan_slices"
EXACT = HERE / "assets" / "synthetic_scan" / "labels.npy"
VOXEL_SIZE = 6.2  # µm

# 1. Read the scan: a folder of slices (or one TIFF or .npy file), as a
#    (z, y, x) array of grey values.
volume = pyshape.load_scan(SCAN)
print(f"scan: {volume.shape} voxels, {volume.dtype}, grey {volume.min()}-{volume.max()}")

# 2. Grey-level classes, read off a histogram of the scan. Particle classes
#    are analysed; ignore classes are left out (a mineral) or masked (a wall
#    darker than the grains). Pores are below the lowest particle class.
#    Start that class as low as the background allows (here just above the
#    wall): each grain's surface is put half-way between the pores (10 000)
#    and the grain (25 000), but never below this bound. From 20 000, the
#    light grains would lose about 14 % of their volume (overlap 0.86).
classes = [
    pyshape.GreyClass("light", 17501, 32000),
    pyshape.GreyClass("heavy", 32001, 50000),
    pyshape.GreyClass("oxide", 50001, 65535, role="ignore"),
    pyshape.GreyClass("wall", 13000, 17000, role="ignore"),
]

# 3. Segment: smooth the noise, remove specks and fill holes smaller than
#    min_region voxels, split touching grains by a watershed (a larger h
#    splits less), and drop grains smaller than min_voxels.
segmentation = pyshape.segment_volume(
    volume, classes, voxel_size=VOXEL_SIZE, smooth_sigma=1.0, min_region=27,
    split="watershed", h=2, min_voxels=50)
print("counts:", segmentation.counts)

# 4. Check the grains against the exact labels: for each grain found, the
#    exact grain it overlaps most, and the overlap (intersection over union).
exact = np.load(EXACT)
for label, name in segmentation.label_classes.items():
    found = segmentation.labels == label
    match = np.bincount(exact[found]).argmax()
    truth = exact == match
    overlap = (found & truth).sum() / (found | truth).sum()
    print(f"  grain {label} ({name}): exact grain {match}, overlap {overlap:.2f}")

# 5. Analyse the grains. Passing the segmentation (not only its labels) adds
#    each grain's class to its results, and a warning for grains that touch
#    ignored voxels, as they may be cut by what was ignored.
grains = pyshape.analyze_labels(segmentation, VOXEL_SIZE, units="um", output_units="um")
for grain in grains:
    if not grain.ok:
        print(f"  grain {grain.label} skipped: {grain.skipped or grain.error}")
        continue
    v = grain.result.values
    print(f"  grain {grain.label}: {grain.result.source_details['class']:5s} "
          f"volume {v['volume']:.3g} µm³, Wadell sphericity {v['sphericity_wadell']:.2f}")
    for warning in grain.result.warnings:
        print("    warning:", warning)
