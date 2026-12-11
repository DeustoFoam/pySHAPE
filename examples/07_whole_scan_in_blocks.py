"""A scan larger than the memory: segment it in blocks, labels on disk, then analyse.

The scan here is small, so a tiny memory budget (20 MB) is set to force the
blocks; with a real scan, leave `memory` out (default: half of the free memory).

Data:     examples/assets/synthetic_scan/scan_slices (as in example 06)
Needs:    pip install "pyshape-particles[voxel]"  (scikit-image, tifffile, SciPy)
Run:      python examples/07_whole_scan_in_blocks.py
Output:   progress lines per stage and block, the counts (3 grains), a check
          that the blocks give the same grains as one pass, the grain
          results, and labels.npy in examples/output/07_whole_scan_in_blocks
"""
import time
from pathlib import Path

import numpy as np

import pyshape

HERE = Path(__file__).resolve().parent
SCAN = HERE / "assets" / "synthetic_scan" / "scan_slices"
OUTPUT = HERE / "output" / "07_whole_scan_in_blocks"
VOXEL_SIZE = 6.2                    # µm
MEMORY = 20e6                       # bytes for the segmentation (forces blocks here)
TIME_LIMIT = 600                    # seconds; then the segmentation is stopped
CLASSES = [pyshape.GreyClass("light", 17501, 32000),        # as in example 06
           pyshape.GreyClass("heavy", 32001, 50000),
           pyshape.GreyClass("oxide", 50001, 65535, role="ignore"),
           pyshape.GreyClass("wall", 13000, 17000, role="ignore")]
SETTINGS = dict(voxel_size=VOXEL_SIZE, smooth_sigma=1.0, min_region=27,
                split="watershed", h=2, min_voxels=50)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # 1. Open the scan without reading it: blocks are read when needed.
    source = pyshape.VolumeSource(SCAN)
    print(f"scan: {source.shape} voxels (z, y, x), {source.dtype}")

    # 2. Where the results go: the labels of a whole scan are large, so write
    #    them to a .npy file on disk (a memory map) instead of keeping them in memory.
    def on_disk(name, shape, dtype):  # name is "labels" or "ignored"
        return np.lib.format.open_memmap(OUTPUT / f"{name}.npy", mode="w+",
                                         dtype=dtype, shape=shape)

    def progress(stage, done, total):  # called as the work advances
        print(f"  {stage}: {done}/{total}")

    deadline = time.monotonic() + TIME_LIMIT

    def cancel():  # asked between blocks; True stops the segmentation
        return time.monotonic() > deadline

    # 3. Segment in blocks within the memory budget.
    try:
        segmentation = pyshape.segment_source(source, CLASSES, memory=MEMORY,
                                              allocate=on_disk, progress=progress,
                                              cancel=cancel, **SETTINGS)
    except pyshape.SegmentationCancelled:
        print("Stopped: the segmentation took longer than the time limit.")
        return
    print("counts:", segmentation.counts)

    # 4. Check: one pass over the whole scan (it fits in memory here) finds the same grains.
    one_pass = pyshape.segment_volume(source.read(), CLASSES, **SETTINGS)
    same = np.array_equal(one_pass.labels, segmentation.labels)
    print(f"same labels as one pass: {same}")

    # 5. Analyse the grains in parallel processes (`workers`). A pool is used
    #    only with at least 4 grains per process, so these 3 grains run in one;
    #    the results and their order do not depend on it.
    grains = pyshape.analyze_labels(segmentation, VOXEL_SIZE, units="um", output_units="um",
                                    workers=2)
    for grain in grains:
        if not grain.ok:
            print(f"  grain {grain.label} skipped: {grain.skipped or grain.error}")
            continue
        v = grain.result.values
        print(f"  grain {grain.label} ({grain.result.source_details['class']}): "
              f"volume {v['volume']:.3g} µm³, Wadell sphericity {v['sphericity_wadell']:.2f}")
    print(f"labels saved in {OUTPUT / 'labels.npy'}; analyse them again later "
          "with load_labels, as in example 05")


# Needed for the parallel processes: on Windows and macOS each process imports
# this file again, and must not start the work a second time.
if __name__ == "__main__":
    main()
