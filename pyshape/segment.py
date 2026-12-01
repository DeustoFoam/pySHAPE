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
block in which a grain reaches the edge of the margin is processed again with
a wider one, so that grains are cut by no block boundary; the counts report
any grain that still could be (``cut_by_blocks``). The background level for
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
        morphology = _require("skimage.morphology")
        foreground = morphology.remove_small_objects(foreground, min_region)
        foreground = morphology.remove_small_holes(foreground, min_region)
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
    margin: Optional[int] = None,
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
        else memory, block_shape=block_shape, margin=margin)


def segment_source(
    source, classes: Sequence[GreyClass | dict], *, crop=None, voxel_size=1.0,
    smooth_sigma: float = 0.0, min_region: int = 0, split: str = "none", h: float = 2.0,
    marker_step: int = 2, min_voxels: int = 1, refine_levels: bool = True,
    memory: Optional[float] = None, block_shape: Optional[Sequence[int]] = None,
    margin: Optional[int] = None,
    allocate: Optional[Callable[[str, tuple, np.dtype], np.ndarray]] = None,
    progress: Optional[Callable[[str, int, int], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> Segmentation:
    """Segment a region of a scan read block by block (see the module notes on memory).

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
    ndimage = _require("scipy.ndimage")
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
    one_block = block_shape is None and math.prod(shape) * BYTES_PER_VOXEL[split] <= budget

    # The margin: the largest reach of a grain from its centroid, on a sample block.
    if not one_block and margin is None:
        report("measuring the grains", 0, 1)
        side = int(min(max(64, (budget / 2 / BYTES_PER_VOXEL[split]) ** (1 / 3)), 320))
        sample = tuple(slice(max(0, n // 2 - side // 2), min(n, n // 2 - side // 2 + side))
                       for n in shape)
        sample_block = run_block(read, sample, inner_faces=_inner_faces(sample, shape))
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
    plan = plan_blocks(shape, split=split, memory=int(budget) if np.isfinite(budget) else 2 ** 62,
                       margin=margin, block_shape=block_shape)
    if one_block:
        plan.update(tiles=[1, 1, 1], blocks=1, core=list(shape), margin=0, largest=list(shape))

    labels = allocate("labels", shape, np.dtype(np.uint32))
    ignored = allocate("ignored", shape, np.dtype(bool)) if has_ignore else None
    label_classes: dict[int, str] = {}
    counts = {"regions": 0, "dropped_small": 0, "dropped_ignored": 0, "dropped_unclassified": 0}
    background = None

    # The background level, from every block (a pass of reading and smoothing only).
    if refine_levels and plan["blocks"] > 1:
        samples = []
        ranges = [_block_ranges(n, k) for n, k in zip(shape, plan["tiles"])]
        total = plan["blocks"]
        done = 0
        for zr in ranges[0]:
            for yr in ranges[1]:
                for xr in ranges[2]:
                    check_cancel()
                    ext = tuple(slice(max(0, a - smooth), min(n, b + smooth))
                                for (a, b), n in zip((zr, yr, xr), shape))
                    raw = read(ext)
                    grey = (ndimage.gaussian_filter(raw.astype(np.float32), smooth_sigma,
                                                    truncate=GAUSSIAN_TRUNCATE)
                            if smooth_sigma > 0 else raw)
                    del raw
                    core = tuple(slice(a - e.start, b - e.start)
                                 for (a, b), e in zip((zr, yr, xr), ext))
                    samples.append(_background_sample(grey[core], [zr[0], yr[0], xr[0]], below,
                                                      threshold, every))
                    del grey
                    done += 1
                    report("background level", done, total)
        sample_values = np.concatenate(samples)
        background = float(np.median(sample_values)) if sample_values.size else None
        del samples, sample_values

    # Segment block by block; each block writes the grains whose centroid is in its core.
    ranges = [_block_ranges(n, k) for n, k in zip(shape, plan["tiles"])]
    blocks = [(zr, yr, xr) for zr in ranges[0] for yr in ranges[1] for xr in ranges[2]]
    margin_now = plan["margin"]
    max_margin = margin_now
    if plan["blocks"] > 1:
        while True:  # the widest margin the memory allows, for blocks that need more
            ext = [min(n, c + 2 * (max_margin + 8)) for n, c in zip(shape, plan["core"])]
            if math.prod(ext) * BYTES_PER_VOXEL[split] > 1.5 * plan["memory"] or \
                    all(e == n for e, n in zip(ext, shape)):
                break
            max_margin += 8
    next_label = 1
    duplicates = cut = 0
    for index, core_ranges in enumerate(blocks):
        check_cancel()
        report("segmenting", index, len(blocks))
        while True:
            ext = tuple(slice(max(0, a - margin_now), min(n, b + margin_now))
                        for (a, b), n in zip(core_ranges, shape))
            block = run_block(read, ext, inner_faces=_inner_faces(ext, shape))
            core = tuple(slice(a - e.start, b - e.start) for (a, b), e in zip(core_ranges, ext))
            owned = []
            touching = False
            for region_id, (box, centroid) in enumerate(zip(block.boxes, block.centroids), 1):
                if box is None:
                    continue
                if not all(c.start <= int(math.floor(p)) < c.stop
                           for c, p in zip(core, centroid)):
                    continue
                owned.append(region_id)
                if any(b.start == 0 and e.start > 0 or b.stop == e.stop - e.start and e.stop < n
                       for b, e, n in zip(box, ext, shape)):
                    touching = True
            if touching and margin_now < max_margin:
                margin_now = min(max_margin, int(margin_now * 1.5) + 8)
                del block
                check_cancel()
                continue  # the same block with a wider margin
            break
        if plan["blocks"] == 1:
            if refine_levels:
                sample_values = _background_sample(block.grey, [0, 0, 0], below, threshold, every)
                background = float(np.median(sample_values)) if sample_values.size else None
        decisions = {}
        for region_id in owned:
            size = int(block.sizes[region_id - 1])
            counts["regions"] += 1
            if size < min_voxels:
                counts["dropped_small"] += 1
                continue
            c = class_of(block.medians[region_id - 1], classes)
            if c is None:
                counts["dropped_unclassified"] += 1
            elif c.role == "ignore":
                counts["dropped_ignored"] += 1
                decisions[region_id] = None
            else:
                decisions[region_id] = c
        grey_dtype = np.result_type(block.grey.dtype, np.float32)
        if plan["blocks"] == 1:
            # The whole region: relabel at once (labels in region order, as without blocks).
            new_ids = np.zeros(len(block.boxes) + 1, dtype=np.uint32)
            levels = np.full(len(block.boxes) + 1, -np.inf, dtype=grey_dtype)
            for region_id, c in decisions.items():
                if c is None:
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
        else:
            for region_id, c in decisions.items():
                if c is None:
                    continue
                box = block.boxes[region_id - 1]
                mask = block.regions[box] == region_id
                level = _level(threshold, background, block.medians[region_id - 1], refine_levels)
                if level is not None:
                    mask &= ~(block.grey[box] < np.asarray(level, dtype=grey_dtype))
                if any(b.start == 0 and e.start > 0 or b.stop == e.stop - e.start and e.stop < n
                       for b, e, n in zip(box, ext, shape)):
                    cut += 1
                target = labels[tuple(slice(b.start + e.start, b.stop + e.start)
                                      for b, e in zip(box, ext))]
                taken = target != 0
                if np.count_nonzero(mask & taken) > 0.5 * max(1, np.count_nonzero(mask)):
                    duplicates += 1  # the same grain, written by a neighbouring block
                    continue
                target[mask & ~taken] = next_label
                label_classes[next_label] = c.name
                counts[c.name] = counts.get(c.name, 0) + 1
                next_label += 1
        if ignored is not None:
            # Every grain of the block in an ignore class, also those another block writes.
            drop = np.zeros(len(block.boxes) + 1, dtype=bool)
            for region_id, box in enumerate(block.boxes, 1):
                if box is not None and block.sizes[region_id - 1] >= min_voxels:
                    c = class_of(block.medians[region_id - 1], classes)
                    drop[region_id] = c is not None and c.role == "ignore"
            target = tuple(slice(a, b) for a, b in core_ranges)
            part = drop[block.regions[core]]
            if below:
                part |= _marked_ignored(block.grey, below, threshold)[core]
            ignored[target] = part
        del block
    report("segmenting", len(blocks), len(blocks))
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
                              "core": plan["core"], "margin": margin_now,
                              "memory_budget_gb": round(plan["memory"] / 1024 ** 3, 2)}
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
