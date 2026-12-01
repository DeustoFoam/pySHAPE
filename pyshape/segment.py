"""Grains from a greyscale 3D scan by grey-level classes (#1).

A deliberately simple segmentation, enough when grains and pores contrast
well, as in dry granular µCT scans. The user defines grey-level ranges, each
a **particle** class (e.g. "quartz" and "heavy minerals", so that a mix of
densities can be analysed) or an **ignore** class (e.g. a mineral to leave
out, or the container wall).

1. After an optional Gaussian filter against noise, the voxels at or above
   the lowest bound of the particle classes form the solid (one threshold, so
   that the edge of a dense grain, blurred through lower grey values, stays
   part of it). Noise is then judged by connectivity: connected specks of
   solid smaller than ``min_region`` voxels become background, and enclosed
   holes smaller than ``min_region`` become solid. Grains are the
   face-connected regions of the solid, optionally split where they touch by
   a watershed of the distance map from its h-maxima.
2. Each grain gets the class that contains the median grey value of its
   interior (the grain without its outer voxel layer). Grains in an ignore
   class, or in no class, are dropped. The surface of each grain is then set
   half-way between the background grey level and the grain's median, as
   for a blurred edge, so that a dense grain is not enlarged by the low
   threshold chosen for lighter grains (``refine_levels``).
3. Ignore ranges below the threshold (e.g. a container wall darker than the
   grains) mark voxels to ignore; thin layers (partial-volume edges of grains)
   are removed by a morphological opening. Grains next to ignored voxels are
   flagged by :func:`pyshape.analyze_labels`.

Memory. The steps above need about :data:`BYTES_PER_VOXEL` bytes per voxel at
their peak (the watershed and its distance map dominate), far more than the
scan itself, so a whole scan rarely fits in memory at once. A region larger
than the memory budget is therefore processed in **blocks**: each block is
segmented with an overlapping margin around it, and a grain belongs to the
block whose core contains its centroid, which writes it whole. The margin is
set from the size of the grains, measured first on a sample block, and a
grain that still reaches the edge of the margin is segmented again on its own,
in a box around it, so that grains are cut by no block boundary; the counts
report any grain that still could be (``cut_by_blocks``). Each block starts from the
planned margin, and blocks can be segmented in several processes at once
(``workers``), sharing the memory budget; the grains are written in block
order, so the labels are the same as in one process. The background level for
``refine_levels`` comes from a first pass over the whole region, so that it
does not depend on the blocks. The labels can be written to a file on disk
(a memory map) instead of memory. A region processed in one block gives the
same result as before blocks existed; in several blocks, a grain can differ
by a few voxels where it touches another grain, as the watershed meets
equal distances in a different order.

The result is a labelled image, as from an external segmentation tool. For
difficult scans (low contrast, strong noise, grains with large contacts, or
touching grains of different density, which are split only by the
watershed) use a dedicated tool such as spam, 3D Slicer or Fiji/MorphoLibJ and
pass the label image to pySHAPE.

Needs the ``voxel`` extra (scikit-image, tifffile).
"""
from __future__ import annotations

import functools
import math
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional, Sequence

import numpy as np

from .voxel import _require, _voxel_size

ROLES = ("particle", "ignore")
SPLIT_METHODS = ("none", "watershed")
#: Peak memory of the segmentation, in bytes per voxel of a block (measured on a
#: 16-bit scan, with some reserve), for each way of separating touching grains.
BYTES_PER_VOXEL = {"watershed": 31.0, "none": 25.0}
#: Bytes per voxel of the region kept after the segmentation (labels and the
#: ignored-voxel mask), in memory or on disk.
BYTES_PER_VOXEL_KEPT = 5.0
BACKGROUND_SAMPLES = 4_000_000   # about this many voxels give the background median
GAUSSIAN_TRUNCATE = 4.0          # scipy's default: the filter reaches 4 sigma


class SegmentationCancelled(RuntimeError):
    """Raised when ``cancel()`` returns true between two blocks."""


@dataclass
class GreyClass:
    """Grains whose median grey value is in ``low <= v <= high`` belong to this class.

    ``role`` is ``"particle"`` (analysed) or ``"ignore"`` (dropped; below the
    particle threshold, the range marks voxels to ignore, e.g. a container).
    """

    name: str
    low: float
    high: float
    role: str = "particle"

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"class '{self.name}': role must be one of {', '.join(ROLES)}")
        self.low, self.high = float(self.low), float(self.high)
        if not np.isfinite(self.low) or np.isnan(self.high) or self.low > self.high:
            raise ValueError(f"class '{self.name}': need a finite low <= high")
        if not self.name:
            raise ValueError("every class needs a name")


@dataclass
class Segmentation:
    """Labels of a greyscale volume and how they were obtained.

    ``labels`` (uint32, 0 = not a grain) has the shape of the volume, in
    memory or as a memory map on disk; ``label_classes`` maps each label to
    its class name; ``ignored`` marks voxels to ignore (None when no ignore
    class marked any). ``counts`` gives the grains kept per class and those
    dropped, and ``settings`` every parameter, for the results and reports.
    """

    labels: np.ndarray
    label_classes: dict[int, str]
    ignored: Optional[np.ndarray]
    counts: dict[str, int] = field(default_factory=dict)
    settings: dict[str, object] = field(default_factory=dict)

    @property
    def n_grains(self) -> int:
        return len(self.label_classes)


def check_classes(classes: Sequence[GreyClass | dict]) -> list[GreyClass]:
    """Validate classes: unique names, no overlapping ranges, at least one particle class."""
    classes = [c if isinstance(c, GreyClass) else GreyClass(**c) for c in classes]
    names = [c.name for c in classes]
    if len(set(names)) != len(names):
        raise ValueError("class names must be unique")
    if not any(c.role == "particle" for c in classes):
        raise ValueError("at least one particle class is needed")
    ordered = sorted(classes, key=lambda c: c.low)
    for a, b in zip(ordered, ordered[1:]):
        if b.low <= a.high:
            raise ValueError(f"the ranges of '{a.name}' and '{b.name}' overlap")
    return classes


def particle_threshold(classes: Sequence[GreyClass]) -> float:
    """Lowest grey value that can belong to a grain: the lowest bound of the particle classes."""
    return min(c.low for c in check_classes(classes) if c.role == "particle")


def class_of(value: float, classes: Sequence[GreyClass]) -> Optional[GreyClass]:
    for c in classes:
        if c.low <= value <= c.high:
            return c
    return None


# --- building blocks ----------------------------------------------------------------


def distance_map(mask: np.ndarray, sampling=None, chunk: int = 16) -> np.ndarray:
    """Euclidean distance of each voxel of ``mask`` to the nearest voxel outside it.

    The values of :func:`scipy.ndimage.distance_transform_edt` (as float32),
    with about 17 instead of 45 bytes per voxel of temporary memory: SciPy
    finds the nearest outside voxel, and the distances are computed a few
    slices at a time, in the same order of operations.
    """
    ndimage = _require("scipy.ndimage")
    if sampling is not None:
        sampling = np.asarray(np.broadcast_to(np.asarray(sampling, dtype=np.float64),
                                              (mask.ndim,)))
    nearest = ndimage.distance_transform_edt(mask, sampling=sampling, return_distances=False,
                                             return_indices=True)
    out = np.empty(mask.shape, dtype=np.float32)
    for z0 in range(0, mask.shape[0], chunk):
        z1 = min(z0 + chunk, mask.shape[0])
        total = None
        for axis in range(mask.ndim):
            index = np.arange(z0, z1) if axis == 0 else np.arange(mask.shape[axis])
            index = index.astype(nearest.dtype).reshape([-1 if a == axis else 1
                                                         for a in range(mask.ndim)])
            d = (nearest[axis, z0:z1] - index).astype(np.float64)
            if sampling is not None:
                d *= sampling[axis]
            d *= d
            total = d if total is None else total + d
        out[z0:z1] = np.sqrt(total)
    return out


def _smooth_radius(sigma: float) -> int:
    return int(GAUSSIAN_TRUNCATE * sigma + 0.5) if sigma > 0 else 0


@dataclass
class _Block:
    """One block's segmentation: smoothed grey values, regions and one record per region."""

    grey: np.ndarray
    foreground: np.ndarray
    regions: np.ndarray
    boxes: list
    sizes: np.ndarray
    medians: np.ndarray
    centroids: np.ndarray   # in block coordinates


def _without_small_parts(foreground: np.ndarray, min_region: int) -> np.ndarray:
    """``foreground`` without connected specks smaller than ``min_region`` voxels, and
    with enclosed holes smaller than that filled.

    scikit-image 0.26 replaced ``min_size`` and ``area_threshold`` by ``max_size``,
    which also removes parts of exactly that size: ``max_size = min_region - 1`` keeps
    the parts of ``min_region`` voxels, as before, with every version."""
    import inspect

    morphology = _require("skimage.morphology")
    if "max_size" in inspect.signature(morphology.remove_small_objects).parameters:
        foreground = morphology.remove_small_objects(foreground, max_size=min_region - 1)
        return morphology.remove_small_holes(foreground, max_size=min_region - 1)
    foreground = morphology.remove_small_objects(foreground, min_size=min_region)
    return morphology.remove_small_holes(foreground, area_threshold=min_region)


def _segment_block(read: Callable, ext, threshold: float, spacing, *, smooth_sigma: float,
                   min_region: int, split: str, h: float, marker_step: int,
                   inner_faces=((False, False),) * 3) -> _Block:
    """Steps 1 and the class measurements of step 2 on the block ``ext`` (slices in the
    region) read by ``read(ext)``. The block is read here, so that its raw voxels can be
    freed once smoothed; its position aligns the marker grid between blocks.
    ``inner_faces`` gives, per axis, whether the lower and upper faces of the block lie
    inside the region: the distance map counts them as background there, since the
    solid beyond them is unknown (taken as solid, it would raise false maxima that
    take markers away from real grains)."""
    ndimage = _require("scipy.ndimage")
    origin = [e.start for e in ext]
    raw = read(ext)
    grey = raw
    if smooth_sigma > 0:
        grey = ndimage.gaussian_filter(raw.astype(np.float32), smooth_sigma,
                                       truncate=GAUSSIAN_TRUNCATE)
    del raw
    foreground = grey >= threshold
    if min_region > 1:
        foreground = _without_small_parts(foreground, min_region)
    if split == "watershed" and foreground.any():
        morphology = _require("skimage.morphology")
        segmentation = _require("skimage.segmentation")
        pad = [(int(lo), int(hi)) for lo, hi in inner_faces]
        if any(lo or hi for lo, hi in pad):
            inside = tuple(slice(lo, lo + n) for (lo, _), n in zip(pad, foreground.shape))
            distance = distance_map(np.pad(foreground, pad), spacing)[inside]
        else:
            distance = distance_map(foreground, spacing)
        step = tuple(slice((-int(o)) % marker_step, None, marker_step) for o in origin)
        coarse, _ = ndimage.label(morphology.h_maxima(distance[step], h),
                                  structure=np.ones((3, 3, 3)))
        regions = _watershed(distance, foreground, coarse, step)
        if regions is None:  # this scikit-image has other internals: its public function
            markers = np.zeros(distance.shape, dtype=np.int32)
            markers[step] = coarse
            np.negative(distance, out=distance)  # the watershed floods from the maxima
            regions = segmentation.watershed(distance, markers, mask=foreground)
            del markers
        del distance, coarse
        unseeded = foreground & (regions == 0)
        if unseeded.any():  # a grain without a marker is kept whole
            extra, _ = ndimage.label(unseeded)
            regions[unseeded] = extra[unseeded] + regions.max()
        del unseeded
    else:
        regions, _ = ndimage.label(foreground)
    n_regions = int(regions.max())
    sizes = np.zeros(n_regions, dtype=np.int64)
    medians = np.full(n_regions, np.nan)
    centroids = np.full((n_regions, 3), np.nan)
    boxes = ndimage.find_objects(regions)
    if n_regions:
        # Class from the median of the interior (the outer voxel layer is blurred),
        # computed grain by grain on its bounding box.
        eroded = ndimage.binary_erosion(foreground)
        for region, box in enumerate(boxes, 1):
            if box is None:
                continue
            own = regions[box] == region
            size = int(np.count_nonzero(own))
            sizes[region - 1] = size
            # Centroid from the projections (no list of voxel coordinates: a cluster of
            # touching grains can hold millions of voxels).
            for axis, s in enumerate(box):
                others = tuple(a for a in range(3) if a != axis)
                profile = own.sum(axis=others, dtype=np.int64)
                centroids[region - 1, axis] = (
                    float(np.dot(profile, np.arange(s.start, s.stop, dtype=np.float64))) / size)
            core = own & eroded[box]
            medians[region - 1] = float(np.median(grey[box][core if core.any() else own]))
        del eroded
    return _Block(grey, foreground, regions, list(boxes), sizes, medians, centroids)


def _watershed(distance: np.ndarray, foreground: np.ndarray, coarse: np.ndarray, step):
    """The watershed of scikit-image (``watershed(-distance, markers, mask=foreground)``,
    markers ``coarse`` on the grid ``step``) with its padded arrays built once, here.

    The public function converts and pads the image, markers and mask, which costs
    about 26 bytes per voxel on top of its inputs; this builds them directly (about
    13) and calls the same flooding routine, so the labels are identical. Returns
    None when this version of scikit-image has other internals.
    """
    try:
        from skimage.segmentation import _watershed as ws

        connectivity, offset = ws._validate_connectivity(3, 1, None)
        flood = ws._watershed_cy.watershed_raveled
        neighbours = ws._offsets_to_raveled_neighbors
    except (ImportError, AttributeError, TypeError):
        return None
    shape = tuple(n + 2 for n in distance.shape)  # a zero border, as the routine requires
    inner = (slice(1, -1),) * 3
    output = np.zeros(shape, dtype=np.int32)
    output[inner][step] = coarse * foreground[step]  # markers inside the mask only
    mask = np.zeros(shape, dtype=np.int8)
    mask[inner] = foreground
    image = np.zeros(shape, dtype=np.float64)
    np.negative(distance, out=image[inner])
    flood(image.ravel(), np.flatnonzero(output), neighbours(shape, connectivity, center=offset),
          mask.ravel(), np.array(image.strides, dtype=np.intp) // image.itemsize, 0.0,
          output.ravel(), False)
    del image, mask
    return np.ascontiguousarray(output[inner])


def _ignore_below(classes: Sequence[GreyClass], threshold: float) -> list[GreyClass]:
    return [c for c in classes if c.role == "ignore" and c.low < threshold]


def _marked_ignored(grey: np.ndarray, below: Sequence[GreyClass], threshold: float):
    """Voxels in the ignore ranges below the threshold, without thin layers (step 3)."""
    ndimage = _require("scipy.ndimage")
    marked = np.zeros(grey.shape, dtype=bool)
    for c in below:
        marked |= (grey >= c.low) & (grey <= min(c.high, threshold))
    return ndimage.binary_opening(marked, structure=np.ones((3, 3, 3)), iterations=1)


def _background_sample(grey: np.ndarray, origin, below: Sequence[GreyClass], threshold: float,
                       every: int) -> np.ndarray:
    """Grey values below the threshold and outside the ignore ranges, at the voxels whose
    region coordinates add up to a multiple of ``every``: the same voxels whatever the
    blocks, so that the background median does not depend on them."""
    oz, oy, ox = (int(o) for o in origin)
    yx = (np.arange(oy, oy + grey.shape[1])[:, None] + np.arange(ox, ox + grey.shape[2])[None, :])
    out = []
    for i in range(grey.shape[0]):
        values = grey[i][(yx + oz + i) % every == 0]
        keep = values < threshold
        for c in below:
            keep &= ~((values >= c.low) & (values <= c.high))
        out.append(values[keep].astype(np.float32))
    return np.concatenate(out) if out else np.zeros(0, np.float32)


# --- planning ------------------------------------------------------------------------


def available_memory() -> Optional[int]:
    """Physical memory available now, in bytes (None if it cannot be read).

    From the operating system, with the standard library only: Windows
    (GlobalMemoryStatusEx), Linux (/proc/meminfo), other POSIX systems (sysconf).
    """
    import os
    import sys

    try:
        if sys.platform == "win32":
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("available", ctypes.c_ulonglong),
                            ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
                            ("total_virtual", ctypes.c_ulonglong),
                            ("available_virtual", ctypes.c_ulonglong),
                            ("available_extended", ctypes.c_ulonglong)]

            status = _Status()
            status.length = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.available)
            return None
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", encoding="ascii") as handle:
                for line in handle:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) * 1024
        return int(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except (OSError, ValueError, AttributeError):
        return None


def default_memory_budget() -> int:
    """Half of the memory available now (at least 1 GiB): the default budget of a segmentation."""
    available = available_memory()
    return max(1024 ** 3, (available or 8 * 1024 ** 3) // 2)


def _extent(n: int, k: int, margin: int) -> tuple[int, int]:
    """Core length and the largest extended length of a block when ``n`` voxels are cut in ``k``."""
    core = math.ceil(n / k)
    sides = 0 if k == 1 else (1 if k == 2 else 2)
    return core, min(n, core + sides * margin)


def plan_blocks(shape: Sequence[int], *, split: str = "watershed", memory: Optional[int] = None,
                margin: int = 48, block_shape: Optional[Sequence[int]] = None) -> dict:
    """How a region of ``shape`` (z, y, x) is cut into blocks for a memory budget (bytes).

    Returns the number of blocks per axis (``tiles``), the core size of a block
    (``core``), the ``margin``, the largest block with its margins
    (``largest``), the total voxels processed (``processed``) and the
    estimated peak memory (``peak_bytes``). One block when the region fits.
    """
    if split not in BYTES_PER_VOXEL:
        raise ValueError(f"split must be one of {', '.join(SPLIT_METHODS)}")
    per_voxel = BYTES_PER_VOXEL[split]
    shape = tuple(int(n) for n in shape)
    memory = default_memory_budget() if memory is None else int(memory)
    if block_shape is not None:
        tiles = tuple(max(1, math.ceil(n / int(c))) for n, c in zip(shape, block_shape))
    elif math.prod(shape) * per_voxel <= memory:
        tiles = (1, 1, 1)
    else:
        best = None
        limits = [max(1, math.ceil(n / 8)) for n in shape]
        for kz in range(1, min(limits[0], 64) + 1):
            for ky in range(1, min(limits[1], 64) + 1):
                for kx in range(1, min(limits[2], 64) + 1):
                    ext = [_extent(n, k, margin)[1] for n, k in zip(shape, (kz, ky, kx))]
                    if math.prod(ext) * per_voxel <= memory:
                        processed = math.prod(min(k * n, n + 2 * margin * (k - 1))
                                              for n, k in zip(shape, (kz, ky, kx)))
                        key = (processed, kz * ky * kx)
                        if best is None or key < best[0]:
                            best = (key, (kz, ky, kx))
                        break  # more blocks along x only adds work
        if best is None:
            raise ValueError(
                f"the memory budget ({memory / 1024 ** 3:.1f} GB) is too small for blocks with "
                f"a margin of {margin} voxels around the grains: allow more memory or choose "
                "a smaller region")
        tiles = best[1]
    cores, ext = zip(*(_extent(n, k, 0 if t == 1 else margin)
                       for n, k, t in zip(shape, tiles, tiles)))
    used_margin = 0 if tiles == (1, 1, 1) else margin
    processed = math.prod(min(k * n, n + 2 * used_margin * (k - 1)) for n, k in zip(shape, tiles))
    return {"tiles": list(tiles), "blocks": math.prod(tiles), "core": list(cores),
            "margin": used_margin, "largest": list(ext), "processed": processed,
            "peak_bytes": int(math.prod(ext) * per_voxel), "memory": memory,
            "kept_bytes": int(math.prod(shape) * BYTES_PER_VOXEL_KEPT)}


def _block_ranges(n: int, k: int) -> list[tuple[int, int]]:
    core = math.ceil(n / k)
    return [(i * core, min(n, (i + 1) * core)) for i in range(k) if i * core < n]


#: Seconds per voxel of a block on one core (watershed, measured on a dry sand scan),
#: used when no sample block was timed.
SECONDS_PER_VOXEL = {"watershed": 4.1e-7, "none": 1.5e-7}
#: How much slower a block runs for each other process running at the same time, as they
#: share the memory bandwidth: on the sand scan, 8 processes ran each block at about half
#: the speed of one (27 blocks: 3.4 times faster instead of 6.75).
CONTENTION = 1 / 7
#: Regions faster than this in one process (estimated) are segmented in one process.
AUTO_MIN_SECONDS = 30.0


def estimate_seconds(plan: dict, workers: int, seconds_per_voxel: float) -> float:
    """Estimated time of a block ``plan`` (:func:`plan_blocks`) run by ``workers`` processes:
    rounds of blocks, each slowed by the processes running beside it (:data:`CONTENTION`)."""
    blocks = plan["blocks"]
    busy = min(workers, blocks)
    return (plan["processed"] / blocks * math.ceil(blocks / busy) * seconds_per_voxel
            * (1 + CONTENTION * (busy - 1)))


def suggest_workers(shape: Sequence[int], *, split: str = "watershed",
                    memory: Optional[float] = None, margin: int = 48,
                    seconds_per_voxel: Optional[float] = None, max_workers: Optional[int] = None,
                    block_shape: Optional[Sequence[int]] = None) -> dict:
    """How many processes segment a region of ``shape`` fastest within ``memory`` (bytes).

    The memory budget is shared by the processes, so more processes mean smaller blocks,
    and more of the work is spent on their margins; the processes also slow each other
    down (:data:`CONTENTION`). Each count from 1 to ``max_workers`` (default: all cores
    but one) is planned with :func:`plan_blocks` and timed by :func:`estimate_seconds`.
    Returns the smallest count within 10 % of the fastest, with its plan, its
    estimated ``seconds``, those of one process (``seconds_one``) and every count tried
    (``options``: workers, blocks, block size with margins, extra work, seconds).
    """
    from .voxel import default_workers

    shape = tuple(int(n) for n in shape)
    budget = default_memory_budget() if memory is None else memory
    per_voxel = seconds_per_voxel or SECONDS_PER_VOXEL[split]
    total = math.prod(shape)
    options = []
    for workers in range(1, max(1, max_workers or default_workers()) + 1):
        share = budget / workers
        try:
            plan = plan_blocks(shape, split=split, block_shape=block_shape, margin=margin,
                               memory=int(share) if math.isfinite(share) else 2 ** 62)
        except ValueError:
            break  # the blocks no longer fit: fewer processes only
        options.append({"workers": workers, "blocks": plan["blocks"], "block": plan["largest"],
                        "extra_work": plan["processed"] / total - 1,
                        "seconds": estimate_seconds(plan, workers, per_voxel), "plan": plan})
    if not options:
        raise ValueError(f"the memory budget ({budget / 1024 ** 3:.1f} GB) is too small for "
                         f"blocks with a margin of {margin} voxels around the grains")
    fastest = min(o["seconds"] for o in options)
    chosen = next(o for o in options if o["seconds"] <= 1.1 * fastest)
    return {**chosen, "seconds_one": options[0]["seconds"], "seconds_per_voxel": per_voxel,
            "options": [{k: v for k, v in o.items() if k != "plan"} for o in options]}


def plan_text(workers: int, plan: dict, seconds: float, seconds_one: Optional[float] = None) -> str:
    """The plan in words, e.g. "8 processes, 60 blocks of 636 × 440 × 396 voxels, about 5 min
    (1 process: about 16 min)"."""
    def duration(s):
        return f"about {max(1, round(s / 60))} min" if s >= 90 else f"about {max(1, round(s))} s"

    blocks = (f"{plan['blocks']} blocks of {' × '.join(map(str, plan['largest']))} voxels"
              if plan["blocks"] > 1 else "one block")
    text = f"{workers} process{'es' if workers > 1 else ''}, {blocks}, {duration(seconds)}"
    if seconds_one is not None and workers > 1:
        text += f" (1 process: {duration(seconds_one)})"
    return text


# --- blocks, here or in worker processes -----------------------------------------------


@dataclass
class _BlockContext:
    """What every block needs: given once to each worker process."""

    source: object
    region: tuple
    shape: tuple
    run_block: Callable
    classes: list
    min_voxels: int
    threshold: float
    below: list
    has_ignore: bool
    refine_levels: bool
    smooth: int
    smooth_sigma: float
    every: int
    memory: float = math.inf       # bytes one process may use (bounds a grain's box)
    per_voxel: float = BYTES_PER_VOXEL["watershed"]

    def read(self, ext):
        return self.source.read(tuple(slice(r.start + s.start, r.start + s.stop)
                                      for r, s in zip(self.region, ext)))


@dataclass
class _BlockOutcome:
    """The grains a block owns, ready to be written: ``grains`` holds, for each, its box
    in the region ((start, stop) per axis), its voxels in the box, its class and whether
    the block's edge cut it; ``ignored`` the ignored voxels of the block's core."""

    repaired: int
    widest: int
    counts: dict
    grains: list
    ignored: Optional[np.ndarray]


def _background_part(context: _BlockContext, ranges) -> np.ndarray:
    """The background sample of one block's core (the first pass over the region)."""
    ndimage = _require("scipy.ndimage")
    ext = tuple(slice(max(0, a - context.smooth), min(n, b + context.smooth))
                for (a, b), n in zip(ranges, context.shape))
    raw = context.read(ext)
    grey = (ndimage.gaussian_filter(raw.astype(np.float32), context.smooth_sigma,
                                    truncate=GAUSSIAN_TRUNCATE)
            if context.smooth_sigma > 0 else raw)
    del raw
    core = tuple(slice(a - e.start, b - e.start) for (a, b), e in zip(ranges, ext))
    return _background_sample(grey[core], [r[0] for r in ranges], context.below,
                              context.threshold, context.every)


def _owned_grains(context: _BlockContext, core_ranges, margin: int,
                  background: Optional[float]) -> _BlockOutcome:
    """Segment one block and keep the grains whose centroid lies in its core.

    A grain that reaches the edge of the block's margin is segmented again on its own,
    in a box around it (:func:`_repaired_grain`), instead of the whole block. The
    result depends on the block alone, not on the order of the blocks."""
    shape = context.shape
    ext = tuple(slice(max(0, a - margin), min(n, b + margin))
                for (a, b), n in zip(core_ranges, shape))
    block = context.run_block(context.read, ext, inner_faces=_inner_faces(ext, shape))
    core = tuple(slice(a - e.start, b - e.start) for (a, b), e in zip(core_ranges, ext))
    counts = dict.fromkeys(("regions", "dropped_small", "dropped_ignored",
                            "dropped_unclassified"), 0)
    grains = []
    repaired, widest = 0, margin
    for region_id, (box, centroid) in enumerate(zip(block.boxes, block.centroids), 1):
        if box is None:
            continue
        if not all(c.start <= int(math.floor(p)) < c.stop for c, p in zip(core, centroid)):
            continue
        # The grain as this block sees it, or, cut by the margin, from a box of its own.
        found, found_ext, grain = block, ext, region_id
        if _at_edge(box, ext, shape):
            repair = _repaired_grain(context, block, ext, region_id, margin)
            if repair is not None:
                found, found_ext, grain, used = repair
                repaired += 1
                widest = max(widest, used)
        counts["regions"] += 1
        if int(found.sizes[grain - 1]) < context.min_voxels:
            counts["dropped_small"] += 1
            continue
        c = class_of(found.medians[grain - 1], context.classes)
        if c is None:
            counts["dropped_unclassified"] += 1
            continue
        if c.role == "ignore":
            counts["dropped_ignored"] += 1
            continue
        own_box = found.boxes[grain - 1]
        mask = found.regions[own_box] == grain
        level = _level(context.threshold, background, found.medians[grain - 1],
                       context.refine_levels)
        if level is not None:
            grey_dtype = np.result_type(found.grey.dtype, np.float32)
            mask &= ~(found.grey[own_box] < np.asarray(level, dtype=grey_dtype))
        grains.append((tuple((b.start + e.start, b.stop + e.start)
                             for b, e in zip(own_box, found_ext)),
                       mask, c.name, _at_edge(own_box, found_ext, shape)))
    ignored = None
    if context.has_ignore:
        ignored = _ignored_core(block, core, context)
    return _BlockOutcome(repaired, widest, counts, grains, ignored)


def _repaired_grain(context: _BlockContext, block, ext, region_id: int, margin: int):
    """A grain cut by the edge of its block's margin, segmented again in a box of its own.

    The box is the grain's box in the block widened by ``margin`` on every side (then
    by half as much again while the grain still reaches the box's edge, within the
    memory of one process). The grain is the region of the new box that covers most
    of the voxels the block gave it. Returns (the box's segmentation, its extent, the
    grain's region, the margin used), or None when not even the first box fits."""
    shape = context.shape
    box = block.boxes[region_id - 1]
    seen = block.regions[box] == region_id
    span = [(b.start + e.start, b.stop + e.start) for b, e in zip(box, ext)]
    found = None
    while True:
        gext = tuple(slice(max(0, a - margin), min(n, b + margin))
                     for (a, b), n in zip(span, shape))
        if math.prod(s.stop - s.start for s in gext) * context.per_voxel > context.memory:
            return found  # the widest box that fits, cut or not
        local = context.run_block(context.read, gext, inner_faces=_inner_faces(gext, shape))
        within = tuple(slice(a - g.start, b - g.start) for (a, b), g in zip(span[:3], gext))
        cover = np.bincount(local.regions[within][seen], minlength=len(local.boxes) + 1)
        cover[0] = 0
        grain = int(cover.argmax())
        if not cover[grain]:
            return found
        found = (local, gext, grain, margin)
        if not _at_edge(local.boxes[grain - 1], gext, shape):
            return found
        margin = int(margin * 1.5) + 8


def _at_edge(box, ext, shape) -> bool:
    """Whether a grain's box reaches a face of its block that lies inside the region."""
    return any(b.start == 0 and e.start > 0 or b.stop == e.stop - e.start and e.stop < n
               for b, e, n in zip(box, ext, shape))


def _ignored_core(block, core, context: _BlockContext) -> np.ndarray:
    """The ignored voxels of a block's core: every grain of the block in an ignore class
    (also those another block writes) and the ignore ranges below the threshold."""
    drop = np.zeros(len(block.boxes) + 1, dtype=bool)
    for region_id, box in enumerate(block.boxes, 1):
        if box is not None and block.sizes[region_id - 1] >= context.min_voxels:
            c = class_of(block.medians[region_id - 1], context.classes)
            drop[region_id] = c is not None and c.role == "ignore"
    part = drop[block.regions[core]]
    if context.below:
        part |= _marked_ignored(block.grey, context.below, context.threshold)[core]
    return part


_CONTEXT: Optional[_BlockContext] = None   # in a worker process: set by _start_worker


def _start_worker(context: _BlockContext) -> None:
    global _CONTEXT
    _CONTEXT = context


def _in_worker(function: Callable, *args):
    return function(_CONTEXT, *args)


class _BlockPool:
    """Runs ``function(context, *task)`` for each task and yields the results in task order:
    in ``workers`` processes, or here with one worker. When the processes cannot start, or
    stop (a worker killed, e.g. for lack of memory), the remaining tasks run here and
    ``note`` says so."""

    def __init__(self, context: _BlockContext, workers: int):
        self.context = context
        self.workers = max(1, int(workers))
        self.executor = None
        self.note: Optional[str] = None
        if self.workers > 1:
            from concurrent.futures import ProcessPoolExecutor

            try:
                self.executor = ProcessPoolExecutor(max_workers=self.workers,
                                                    initializer=_start_worker,
                                                    initargs=(context,))
            except (OSError, ImportError, NotImplementedError) as exc:
                self.workers, self.note = 1, f"one process: the workers could not start ({exc})"

    def map(self, function: Callable, tasks: Sequence[tuple], check_cancel: Callable[[], None]):
        from collections import deque
        from concurrent.futures import TimeoutError as Pending
        from concurrent.futures.process import BrokenProcessPool

        tasks = list(tasks)
        position = 0
        queue: deque = deque()
        while self.executor is not None and (position < len(tasks) or queue):
            # Twice as many tasks as workers are queued, so that none waits for the merge.
            while position < len(tasks) and len(queue) < 2 * self.workers:
                task = tasks[position]
                queue.append((self.executor.submit(_in_worker, function, *task), task))
                position += 1
            future, task = queue.popleft()
            try:
                while True:
                    check_cancel()
                    try:
                        result = future.result(timeout=0.5)
                        break
                    except Pending:
                        continue
            except BrokenProcessPool:
                self.close(terminate=True)
                self.note = ("the worker processes stopped (out of memory?): the remaining "
                             "blocks ran in one process")
                tasks = [task, *(t for _, t in queue), *tasks[position:]]
                position = 0
                break
            yield result
        for task in tasks[position:]:
            check_cancel()
            yield function(self.context, *task)

    def close(self, terminate: bool = False) -> None:
        """Stop the processes: at once with ``terminate`` (Stop, or an error), else when idle."""
        executor, self.executor = self.executor, None
        if executor is None:
            return
        if terminate:
            stop = getattr(executor, "terminate_workers", None)   # Python 3.14
            if stop is not None:
                stop()
            else:
                for process in list((getattr(executor, "_processes", None) or {}).values()):
                    process.terminate()
        executor.shutdown(wait=not terminate, cancel_futures=True)


# --- segmentation ------------------------------------------------------------------------


class _ArraySource:
    """An in-memory volume read like a :class:`pyshape.voxel.VolumeSource`."""

    def __init__(self, volume: np.ndarray):
        self.volume = volume
        self.shape = volume.shape
        self.dtype = volume.dtype

    def read(self, crop):
        return self.volume[tuple(crop)]


def segment_volume(
    volume: np.ndarray, classes: Sequence[GreyClass | dict], *, voxel_size=1.0,
    smooth_sigma: float = 0.0, min_region: int = 0, split: str = "none", h: float = 2.0,
    marker_step: int = 2, min_voxels: int = 1, refine_levels: bool = True,
    memory: Optional[int] = None, block_shape: Optional[Sequence[int]] = None,
    margin: Optional[int] = None, workers: int | str = 1,
) -> Segmentation:
    """Label the grains of a greyscale volume (indexed z, y, x); see the module notes.

    ``smooth_sigma`` (voxels) applies a Gaussian filter first, which removes
    speckle from noisy scans. ``min_region`` (voxels) removes connected
    specks of solid and fills enclosed holes smaller than that. ``split=
    "watershed"`` separates touching grains with a watershed of the
    (anisotropic) distance map, started from its h-maxima: a larger ``h``
    (voxels) splits less. The maxima are searched on every ``marker_step``-th
    voxel (2 by default, about twice as fast as 1); a grain left without a
    marker is kept whole. Grains with fewer than ``min_voxels`` voxels are
    dropped. With ``refine_levels`` (default), each grain keeps only its
    voxels at or above half-way between the background level (median grey
    value of the voxels below the threshold, without ignore ranges) and its
    own median, never below the threshold.

    The volume is processed in one block unless ``memory`` (a budget in
    bytes) or ``block_shape`` (the core of a block, for tests) asks for
    blocks; see :func:`segment_source`, which reads a scan block by block.
    """
    return segment_source(
        _ArraySource(np.asarray(volume) if not isinstance(volume, np.ndarray) else volume),
        classes, voxel_size=voxel_size, smooth_sigma=smooth_sigma, min_region=min_region,
        split=split, h=h, marker_step=marker_step, min_voxels=min_voxels,
        refine_levels=refine_levels, memory=float("inf") if memory is None and block_shape is None
        else memory, block_shape=block_shape, margin=margin, workers=workers)


def segment_source(
    source, classes: Sequence[GreyClass | dict], *, crop=None, voxel_size=1.0,
    smooth_sigma: float = 0.0, min_region: int = 0, split: str = "none", h: float = 2.0,
    marker_step: int = 2, min_voxels: int = 1, refine_levels: bool = True,
    memory: Optional[float] = None, block_shape: Optional[Sequence[int]] = None,
    margin: Optional[int] = None,
    allocate: Optional[Callable[[str, tuple, np.dtype], np.ndarray]] = None,
    progress: Optional[Callable[[str, int, int], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
    workers: int | str = 1,
    on_plan: Optional[Callable[[dict], None]] = None,
) -> Segmentation:
    """Segment a region of a scan read block by block (see the module notes on memory).

    ``workers`` > 1 segments that many blocks at once in separate processes; the
    memory budget is shared between them, so the blocks are smaller. The labels
    are those of one process with the same blocks. ``workers="auto"`` chooses the
    number with :func:`suggest_workers`, from the margin and the speed measured on
    the sample block; a region that one process segments in under
    :data:`AUTO_MIN_SECONDS` (estimated) stays in one process. ``on_plan(info)`` is
    called once the blocks are planned, with the processes, blocks, estimated
    seconds and the plan in words (``text``); ``settings["parallel"]`` keeps it.

    ``source`` has a ``shape`` and ``read(crop)`` returning the voxels of a
    ``(z, y, x)`` tuple of slices, as :class:`pyshape.voxel.VolumeSource`;
    ``crop`` selects the region (default: all). ``memory`` is the budget in
    bytes (default: half of the memory available now); the region is cut into
    blocks only if it does not fit. ``margin`` (voxels) overrides the margin
    measured from the grains. ``allocate(name, shape, dtype)`` provides the
    zero-filled output arrays ``"labels"`` and ``"ignored"`` (e.g. memory maps
    on disk; default: in memory). ``progress(stage, done, total)`` is called
    as the work advances, and ``cancel()`` is asked between blocks: when it
    returns true, :class:`SegmentationCancelled` is raised.
    """
    _require("scipy.ndimage")  # a clear message before any work, if SciPy is missing
    classes = check_classes(classes)
    if split not in SPLIT_METHODS:
        raise ValueError(f"split must be one of {', '.join(SPLIT_METHODS)}")
    if marker_step < 1:
        raise ValueError("marker_step must be at least 1")
    if len(source.shape) != 3:
        raise ValueError("the volume must be 3D (z, y, x)")
    crop = list(crop or ()) + [None] * 3
    region = tuple(slice(*(s or slice(None)).indices(n)[:2]) for s, n in zip(crop, source.shape))
    shape = tuple(s.stop - s.start for s in region)
    if min(shape) <= 0:
        raise ValueError("the region is empty")
    dx, dy, dz = _voxel_size(voxel_size)
    spacing = np.array([dz, dy, dx]) / min(dx, dy, dz)  # distances in voxels
    threshold = particle_threshold(classes)
    below = _ignore_below(classes, threshold)
    has_ignore = any(c.role == "ignore" for c in classes)
    every = max(7, math.ceil(math.prod(shape) / BACKGROUND_SAMPLES))
    smooth = _smooth_radius(smooth_sigma)
    started = time.monotonic()

    def report(stage, done, total):
        if progress is not None:
            progress(stage, done, total)

    def check_cancel():
        if cancel is not None and cancel():
            raise SegmentationCancelled("segmentation stopped")

    def read(ext):
        return source.read(tuple(slice(r.start + s.start, r.start + s.stop)
                                 for r, s in zip(region, ext)))

    allocate = allocate or _allocate_in_memory
    run_block = functools.partial(_segment_block, threshold=threshold, spacing=spacing,
                                  smooth_sigma=smooth_sigma, min_region=min_region, split=split,
                                  h=h, marker_step=marker_step)
    budget = default_memory_budget() if memory is None else memory

    def fits(share):
        return block_shape is None and math.prod(shape) * BYTES_PER_VOXEL[split] <= share

    auto = workers == "auto"
    if auto:  # the most processes worth considering, until the plan
        from .voxel import default_workers

        slow = math.prod(shape) * SECONDS_PER_VOXEL[split] > AUTO_MIN_SECONDS
        workers = default_workers() if slow else 1
    else:
        workers = max(1, int(workers or 1))
    seconds_per_voxel = None

    # The margin: the largest reach of a grain from its centroid, on a sample block, which
    # also times the segmentation of this scan.
    if not fits(budget / workers) and margin is None:
        report("measuring the grains", 0, 1)
        side = int(min(max(64, (budget / 2 / BYTES_PER_VOXEL[split]) ** (1 / 3)), 320))
        sample = tuple(slice(max(0, n // 2 - side // 2), min(n, n // 2 - side // 2 + side))
                       for n in shape)
        timed = time.perf_counter()
        sample_block = run_block(read, sample, inner_faces=_inner_faces(sample, shape))
        seconds_per_voxel = ((time.perf_counter() - timed)
                             / math.prod(s.stop - s.start for s in sample))
        reach = 0.0
        for box, size, centroid in zip(sample_block.boxes, sample_block.sizes,
                                       sample_block.centroids):
            if box is None or size < min_voxels:
                continue
            if any(b.start == 0 and s.start > 0 or b.stop == s.stop - s.start and s.stop < n
                   for b, s, n in zip(box, sample, shape)):
                continue  # cut by the sample block: its size is unknown
            reach = max(reach, *(max(c - b.start, b.stop - 1 - c) for b, c in zip(box, centroid)))
        del sample_block
        margin = int(math.ceil(reach)) + smooth + 8 if reach else side // 2
        check_cancel()
    margin = max(int(margin or 0), smooth + 2)
    seconds_one = None
    if auto and workers > 1:
        suggestion = suggest_workers(shape, split=split, memory=budget, margin=margin,
                                     seconds_per_voxel=seconds_per_voxel, max_workers=workers,
                                     block_shape=block_shape)
        workers, seconds_one = suggestion["workers"], suggestion["seconds_one"]
    per_worker = budget / workers   # each process holds one block at a time
    one_block = fits(per_worker)
    plan = plan_blocks(shape, split=split,
                       memory=int(per_worker) if np.isfinite(per_worker) else 2 ** 62,
                       margin=margin, block_shape=block_shape)
    if one_block:
        plan.update(tiles=[1, 1, 1], blocks=1, core=list(shape), margin=0, largest=list(shape),
                    processed=math.prod(shape))
    workers = min(workers, plan["blocks"])
    estimate = estimate_seconds(plan, workers, seconds_per_voxel or SECONDS_PER_VOXEL[split])
    parallel = {"processes": workers, "chosen": "auto" if auto else "given",
                "blocks": plan["blocks"], "estimated_seconds": round(estimate, 1),
                "seconds_per_voxel": seconds_per_voxel,
                "text": plan_text(workers, plan, estimate, seconds_one)}
    if on_plan is not None:
        on_plan(dict(parallel))

    labels = allocate("labels", shape, np.dtype(np.uint32))
    ignored = allocate("ignored", shape, np.dtype(bool)) if has_ignore else None
    label_classes: dict[int, str] = {}
    counts = {"regions": 0, "dropped_small": 0, "dropped_ignored": 0, "dropped_unclassified": 0}
    background = None
    context = _BlockContext(source=source, region=region, shape=shape, run_block=run_block,
                            classes=classes, min_voxels=min_voxels, threshold=threshold,
                            below=below, has_ignore=has_ignore, refine_levels=refine_levels,
                            smooth=smooth, smooth_sigma=smooth_sigma, every=every)
    next_label = 1
    duplicates = cut = repaired = 0
    widest = plan["margin"]
    used_workers, note = 1, None

    if plan["blocks"] == 1:
        # The whole region in one block: relabel at once (labels in region order).
        report("segmenting", 0, 1)
        whole = tuple(slice(0, n) for n in shape)
        block = run_block(read, whole, inner_faces=_inner_faces(whole, shape))
        if refine_levels:
            sample_values = _background_sample(block.grey, [0, 0, 0], below, threshold, every)
            background = float(np.median(sample_values)) if sample_values.size else None
        new_ids = np.zeros(len(block.boxes) + 1, dtype=np.uint32)
        levels = np.full(len(block.boxes) + 1, -np.inf,
                         dtype=np.result_type(block.grey.dtype, np.float32))
        for region_id, box in enumerate(block.boxes, 1):
            if box is None:
                continue
            counts["regions"] += 1
            if int(block.sizes[region_id - 1]) < min_voxels:
                counts["dropped_small"] += 1
                continue
            c = class_of(block.medians[region_id - 1], classes)
            if c is None:
                counts["dropped_unclassified"] += 1
                continue
            if c.role == "ignore":
                counts["dropped_ignored"] += 1
                continue
            new_ids[region_id] = next_label
            label_classes[next_label] = c.name
            counts[c.name] = counts.get(c.name, 0) + 1
            level = _level(threshold, background, block.medians[region_id - 1], refine_levels)
            if level is not None:
                levels[region_id] = level
            next_label += 1
        for z0 in range(0, shape[0], 16):
            part = block.regions[z0:z0 + 16]
            out = new_ids[part]
            out[block.grey[z0:z0 + 16] < levels[part]] = 0
            labels[z0:z0 + 16] = out
        if ignored is not None:
            ignored[...] = _ignored_core(block, whole, context)
        del block
        report("segmenting", 1, 1)
    else:
        ranges = [_block_ranges(n, k) for n, k in zip(shape, plan["tiles"])]
        blocks = [(zr, yr, xr) for zr in ranges[0] for yr in ranges[1] for xr in ranges[2]]
        # A grain cut by its block's margin is segmented again in a box of its own, within
        # the memory of one process.
        context.memory, context.per_voxel = plan["memory"], BYTES_PER_VOXEL[split]
        pool = _BlockPool(context, min(workers, len(blocks)))
        try:
            # The background level, from every block (a pass of reading and smoothing only).
            if refine_levels:
                samples = []
                for done, values in enumerate(
                        pool.map(_background_part, [(b,) for b in blocks], check_cancel), 1):
                    samples.append(values)
                    report("background level", done, len(blocks))
                sample_values = np.concatenate(samples)
                background = float(np.median(sample_values)) if sample_values.size else None
                del samples, sample_values
            # Each block writes the grains whose centroid is in its core, in block order.
            report("segmenting", 0, len(blocks))
            tasks = [(b, plan["margin"], background) for b in blocks]
            for index, outcome in enumerate(pool.map(_owned_grains, tasks, check_cancel), 1):
                widest = max(widest, outcome.widest)
                repaired += outcome.repaired
                for key, value in outcome.counts.items():
                    counts[key] += value
                for box, mask, name, at_edge in outcome.grains:
                    cut += at_edge
                    target = labels[tuple(slice(a, b) for a, b in box)]
                    taken = target != 0
                    if np.count_nonzero(mask & taken) > 0.5 * max(1, np.count_nonzero(mask)):
                        duplicates += 1  # the same grain, written by a neighbouring block
                        continue
                    target[mask & ~taken] = next_label
                    label_classes[next_label] = name
                    counts[name] = counts.get(name, 0) + 1
                    next_label += 1
                if ignored is not None:
                    ignored[tuple(slice(a, b) for a, b in blocks[index - 1])] = outcome.ignored
                del outcome
                report("segmenting", index, len(blocks))
        except BaseException:
            pool.close(terminate=True)
            raise
        used_workers, note = pool.workers, pool.note
        pool.close()
    if plan["blocks"] > 1:
        counts["duplicates_at_block_seams"] = duplicates
        counts["cut_by_blocks"] = cut
    if ignored is not None and not ignored.any():
        ignored = None
    settings = {
        "classes": [asdict(c) for c in classes], "threshold": threshold,
        "smooth_sigma": smooth_sigma, "min_region": min_region, "split": split,
        "h": h if split == "watershed" else None,
        "marker_step": marker_step if split == "watershed" else None, "min_voxels": min_voxels,
        "class_from": "median grey value of the grain interior",
        "refine_levels": refine_levels,
        "background": background if refine_levels and label_classes else None,
    }
    if plan["blocks"] > 1:
        settings["blocks"] = {"count": plan["blocks"], "tiles": plan["tiles"],
                              "core": plan["core"], "margin": plan["margin"],
                              "grains_repaired": repaired, "widest_repair_margin": widest,
                              "processes": used_workers,
                              "memory_budget_gb": round(budget / 1024 ** 3, 2),
                              "memory_per_process_gb": round(plan["memory"] / 1024 ** 3, 2)}
        if note:
            settings["blocks"]["note"] = note
    parallel["processes"] = used_workers
    settings["parallel"] = parallel
    settings["seconds"] = round(time.monotonic() - started, 1)
    return Segmentation(labels, label_classes, ignored, counts, settings)


def _inner_faces(ext, shape):
    """Per axis, whether the lower and upper faces of block ``ext`` are inside the region."""
    return tuple((e.start > 0, e.stop < n) for e, n in zip(ext, shape))


def _allocate_in_memory(name: str, shape: tuple, dtype) -> np.ndarray:
    return np.zeros(shape, dtype=dtype)


def _level(threshold: float, background: Optional[float], median: float,
           refine: bool) -> Optional[float]:
    """Surface level of a grain (step 2), or None when it stays at the threshold."""
    if not refine or background is None:
        return None
    level = max(threshold, 0.5 * (background + median))
    return level if level > threshold else None
