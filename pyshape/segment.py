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

The result is a labelled image, as from an external segmentation tool. For
difficult scans (low contrast, strong noise, grains with large contacts, or
touching grains of different density, which are split only by the
watershed) use a dedicated tool such as spam, 3D Slicer or Fiji/MorphoLibJ and
pass the label image to pySHAPE.

Needs the ``voxel`` extra (scikit-image, tifffile).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional, Sequence

import numpy as np

from .voxel import _require, _voxel_size

ROLES = ("particle", "ignore")
SPLIT_METHODS = ("none", "watershed")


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

    ``labels`` (uint32, 0 = not a grain) has the shape of the volume;
    ``label_classes`` maps each label to its class name; ``ignored`` marks
    voxels to ignore (None when no ignore class marked any). ``counts`` gives
    the grains kept per class and those dropped, and ``settings`` every
    parameter, for the results and reports.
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


def segment_volume(
    volume: np.ndarray, classes: Sequence[GreyClass | dict], *, voxel_size=1.0,
    smooth_sigma: float = 0.0, min_region: int = 0, split: str = "none", h: float = 2.0,
    marker_step: int = 2, min_voxels: int = 1, refine_levels: bool = True,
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
    """
    ndimage = _require("scipy.ndimage")
    classes = check_classes(classes)
    if split not in SPLIT_METHODS:
        raise ValueError(f"split must be one of {', '.join(SPLIT_METHODS)}")
    if volume.ndim != 3:
        raise ValueError("the volume must be 3D (z, y, x)")
    dx, dy, dz = _voxel_size(voxel_size)
    grey = volume
    if smooth_sigma > 0:
        grey = ndimage.gaussian_filter(volume.astype(np.float32), smooth_sigma)
    if marker_step < 1:
        raise ValueError("marker_step must be at least 1")
    threshold = particle_threshold(classes)
    foreground = grey >= threshold
    if min_region > 1:
        morphology = _require("skimage.morphology")
        foreground = morphology.remove_small_objects(foreground, min_region)
        foreground = morphology.remove_small_holes(foreground, min_region)
    if split == "watershed" and foreground.any():
        morphology = _require("skimage.morphology")
        segmentation = _require("skimage.segmentation")
        spacing = np.array([dz, dy, dx]) / min(dx, dy, dz)  # distances in voxels
        distance = ndimage.distance_transform_edt(foreground, sampling=spacing).astype(np.float32)
        step = (slice(None, None, marker_step),) * 3
        coarse, _ = ndimage.label(morphology.h_maxima(distance[step], h),
                                  structure=np.ones((3, 3, 3)))
        markers = np.zeros(distance.shape, dtype=np.int32)
        markers[step] = coarse
        regions = segmentation.watershed(-distance, markers, mask=foreground)
        del distance, markers, coarse
        unseeded = foreground & (regions == 0)
        if unseeded.any():  # a grain without a marker is kept whole
            extra, _ = ndimage.label(unseeded)
            regions[unseeded] = extra[unseeded] + regions.max()
    else:
        regions, _ = ndimage.label(foreground)
    n_regions = int(regions.max())
    counts = {"regions": n_regions, "dropped_small": 0, "dropped_ignored": 0,
              "dropped_unclassified": 0}
    label_classes: dict[int, str] = {}
    labels = np.zeros(volume.shape, dtype=np.uint32)
    ignored = np.zeros(volume.shape, dtype=bool)
    if n_regions:
        index = np.arange(1, n_regions + 1)
        # Class from the median of the interior (the outer voxel layer is blurred),
        # computed grain by grain on its bounding box.
        eroded = ndimage.binary_erosion(foreground)
        sizes = np.zeros(n_regions, dtype=np.int64)
        medians = np.full(n_regions, np.nan)
        for region, box in enumerate(ndimage.find_objects(regions), 1):
            if box is None:
                continue
            own = regions[box] == region
            sizes[region - 1] = int(own.sum())
            core = own & eroded[box]
            medians[region - 1] = float(np.median(grey[box][core if core.any() else own]))
        boxes = ndimage.find_objects(regions)
        new_ids = np.zeros(n_regions + 1, dtype=np.uint32)
        drop = np.zeros(n_regions + 1, dtype=bool)
        levels = {}
        next_label = 1
        for region, size, median in zip(index, sizes, medians):
            if size < min_voxels:
                counts["dropped_small"] += 1
                continue
            c = class_of(median, classes)
            if c is None:
                counts["dropped_unclassified"] += 1
            elif c.role == "ignore":
                counts["dropped_ignored"] += 1
                drop[region] = True
            else:
                new_ids[region] = next_label
                levels[next_label] = (region, median)
                label_classes[next_label] = c.name
                counts[c.name] = counts.get(c.name, 0) + 1
                next_label += 1
        labels = new_ids[regions]
        ignored |= drop[regions]
        if refine_levels and levels:
            below_threshold = ~foreground & (grey < threshold)
            for c in classes:
                if c.role == "ignore" and c.low < threshold:
                    below_threshold &= ~((grey >= c.low) & (grey <= c.high))
            sample = grey[below_threshold][::7]
            background = float(np.median(sample)) if sample.size else None
            if background is not None:
                for label, (region, median) in levels.items():
                    level = max(threshold, 0.5 * (background + median))
                    if level > threshold:
                        box = boxes[region - 1]
                        view = labels[box]
                        view[(view == label) & (grey[box] < level)] = 0
    # Ignore ranges below the threshold mark voxels (thin grain edges removed by an opening).
    below = [c for c in classes if c.role == "ignore" and c.low < threshold]
    if below:
        marked = np.zeros(volume.shape, dtype=bool)
        for c in below:
            marked |= (grey >= c.low) & (grey <= min(c.high, threshold))
        ignored |= ndimage.binary_opening(marked, structure=np.ones((3, 3, 3)), iterations=1)
    settings = {
        "classes": [asdict(c) for c in classes], "threshold": threshold,
        "smooth_sigma": smooth_sigma, "min_region": min_region, "split": split,
        "h": h if split == "watershed" else None,
        "marker_step": marker_step if split == "watershed" else None, "min_voxels": min_voxels,
        "class_from": "median grey value of the grain interior",
        "refine_levels": refine_levels,
        "background": None if not (refine_levels and n_regions and levels) else background,
    }
    return Segmentation(labels, label_classes, ignored if ignored.any() else None, counts, settings)
