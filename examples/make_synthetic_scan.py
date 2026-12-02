"""Write a small synthetic µCT case in examples/assets/synthetic_scan/.

    python examples/make_synthetic_scan.py

A greyscale scan (one 16-bit TIFF per slice) of grains of known size, and
the labelled image of the same grains, to try the Scan page and
``pyshape-voxel`` on known answers. The grey levels imitate a dry sand scan:
dark pores, grains of two densities, a denser inclusion, and a container
wall darker than the grains; edges are blurred (partial volume) and noise is
added. NumPy, SciPy and tifffile (the ``voxel`` extra), fixed seed.

The files are committed; this script documents how they were made. See
README.md in the output folder for the expected results.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy import ndimage

OUT = Path(__file__).resolve().parent / "assets" / "synthetic_scan"
SHAPE = (80, 90, 110)                    # z, y, x
#: (label, centre x, y, z, radius in voxels, grey level, class)
GRAINS = [
    (1, 40, 30, 25, 15, 25000, "light"),
    (2, 40, 30, 52, 14, 25000, "light"),   # touches grain 1: separated by the watershed
    (3, 40, 65, 55, 13, 40000, "heavy"),
    (4, 40, 70, 20, 9, 60000, "oxide"),    # a dense grain to leave out (ignore class)
]
BACKGROUND, WALL = 10000, 15000          # pores, and the container wall at x >= 100
NOISE = 1500.0


def ball(centre, radius):
    z, y, x = np.indices(SHAPE)
    return (x - centre[0]) ** 2 + (y - centre[1]) ** 2 + (z - centre[2]) ** 2 <= radius ** 2


def main() -> None:
    import tifffile

    labels = np.zeros(SHAPE, dtype=np.uint8)
    grey = np.full(SHAPE, float(BACKGROUND))
    for label, x, y, z, radius, level, _ in GRAINS:
        inside = ball((x, y, z), radius) & (labels == 0)
        labels[inside] = label
        grey[inside] = level
    grey[:, :, 100:] = WALL
    grey = ndimage.gaussian_filter(grey, 1.0)  # blurred edges, as in a reconstruction
    grey += np.random.default_rng(0).normal(0.0, NOISE, SHAPE)
    scan = np.clip(np.rint(grey), 0, 65535).astype(np.uint16)

    slices = OUT / "scan_slices"
    slices.mkdir(parents=True, exist_ok=True)
    for old in slices.glob("*.tif"):
        old.unlink()
    for z in range(SHAPE[0]):
        tifffile.imwrite(slices / f"slice_{z:03d}.tif", scan[z])
    np.save(OUT / "labels.npy", labels)
    for label, *_ in GRAINS:
        print(f"label {label}: {int((labels == label).sum())} voxels")


if __name__ == "__main__":
    main()
