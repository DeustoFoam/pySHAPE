"""Grains of a 3D image (a µCT scan or a labelled image), meshed and analysed (#1).

The grains come from either input:

* a **labelled image**: one integer per grain, 0 for the background, as written
  by segmentation tools (spam, 3D Slicer, Fiji/MorphoLibJ, Avizo, ...), read by
  :func:`load_labels`;
* a **greyscale scan**, read by :func:`load_scan` (or a crop of it through
  :class:`VolumeSource`) and labelled by :func:`pyshape.segment.segment_volume`
  from grey-level classes; :func:`analyze_labels` accepts its
  :class:`~pyshape.segment.Segmentation` directly, with the class of each grain.

Each label is cropped, padded so that its surface is closed, meshed by
marching cubes (scikit-image, Lewiner variant) at level 0.5 of its mask,
scaled by the voxel size and analysed by :func:`pyshape.analyze_mesh` like any
other particle. Two other meshings are options (``meshing``, issue #44):
``"blur"`` meshes the mask after a Gaussian blur, and ``"grey"`` meshes the
grey values of the scan at the grain's own surface level, so that the
surface follows the scan with sub-voxel accuracy where the grain faces a pore
(at contacts with other grains it still follows the labels). Taubin
smoothing of the mesh before the analysis (``smoothing``) is a separate
option, which leaves exported meshes unchanged. The command line (``pyshape-voxel``) and the Scan page of the
browser interface use these functions.

Axes and units. The array is indexed ``(z, y, x)``: slice, row, column. The
voxel size is given as ``(dx, dy, dz)`` (or one number for cubic voxels) in
the input ``units``, and mesh coordinates are ``x = column * dx``,
``y = row * dy``, ``z = slice * dz``. Every descriptor is invariant to the
reflection this may imply with respect to how the image is displayed.

Resolution (validation study of issue #43, ``validation/voxel_study.py``). A
mesh of the voxel mask is terraced: its surface area is about 8 % too large
(6-11 %) at any resolution, which lowers the Wadell sphericity by about 0.07
and distorts the surface orientation tensor (C, F, E off by up to 0.2). Volume,
inertia and the principal dimensions converge with resolution. Greyscale
meshing, or Taubin smoothing (``smoothing`` of about 20 passes), removes most
of the area bias. Each grain reports its size in voxels (``voxels_across``:
diameter of the sphere of equal voxel volume) and gets a warning below the
size given by :func:`min_voxels_across` for its meshing and smoothing, from
which the study found the volume within 2 % and S, I, L within 5 % for every
particle tested. By
default the mask is meshed as it is, so that the results describe the
labelled grain exactly (the smoothing option of the segmentation acts on the
grey values, before the grains are labelled).

Needs the ``voxel`` extra (scikit-image, tifffile; SciPy comes with
scikit-image). Importing :mod:`pyshape` loads none of them.
"""
from __future__ import annotations

import json
import time
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence, Union

import numpy as np

from .analysis import AnalysisResult, analyze_mesh
from .form import check_classification

#: Size (equivalent diameter, in voxels) below which a grain gets a resolution
#: warning, for the default meshing (``"mask"``). From the validation study of
#: issue #43 (``validation/results/voxel_min_across.json``): from this size, the
#: volume was within 2 % and S, I, L within 5 % for every particle, orientation
#: and offset tested (the limit comes from flat particles, whose short side is
#: a fraction of the equivalent diameter).
MIN_VOXELS_ACROSS = 50.0
#: The same threshold for each meshing, without Taubin smoothing.
MIN_VOXELS_ACROSS_BY_MESHING = {"mask": 50.0, "blur": 30.0, "grey": 20.0}
#: With Taubin smoothing (``smoothing=N``), from the same study: the mask with 10
#: passes from 40, with 20 passes from 30; the grey surface with 10 passes from 30
#: (smoothing an already smooth surface only shrinks small grains). Pass counts
#: between the measured ones take the limit of the next lower count measured.
MIN_VOXELS_ACROSS_SMOOTHED = {"mask": ((20, 30.0), (10, 40.0)), "grey": ((10, 30.0),)}
#: Value of ``AnalysisResult.reader`` for grains meshed from a labelled image.
READER_LABELS = "labels-marching-cubes"
MESHING_DESCRIPTION = "marching cubes (Lewiner) of the label mask at level 0.5 (not blurred)"
#: Meshing methods of :func:`analyze_labels` (``meshing=``).
MESHING_METHODS = ("mask", "blur", "grey")
#: Default sigma, in voxels, of ``meshing="blur"``.
BLUR_SIGMA = 0.7
LABEL_EXTENSIONS = (".tif", ".tiff", ".npy")
_INSTALL = "install the voxel extra: pip install 'pyshape-particles[voxel]'"

VoxelSize = Union[float, Sequence[float]]


def _require(module: str):
    try:
        return __import__(module, fromlist=["_"])
    except ModuleNotFoundError as exc:
        raise ImportError(f"{module} is needed to read labelled images; {_INSTALL}") from exc


def _voxel_size(voxel_size: Optional[VoxelSize]) -> Optional[tuple[float, float, float]]:
    """(dx, dy, dz) from one number or three; None stays None."""
    if voxel_size is None:
        return None
    values = np.atleast_1d(np.asarray(voxel_size, dtype=float))
    if values.shape == (1,):
        values = np.repeat(values, 3)
    if values.shape != (3,) or not np.all(np.isfinite(values)) or np.any(values <= 0):
        raise ValueError("voxel_size must be one positive number or three (dx, dy, dz)")
    return tuple(float(v) for v in values)


@dataclass
class LabelImage:
    """A labelled image and where it came from.

    Attributes
    ----------
    labels : ndarray of int
        Labels indexed ``(z, y, x)``; 0 is not a grain.
    voxel_size : (dx, dy, dz) or None
        In the input units, or None when it was not given.
    source_path : Path or None
        The file or folder read.
    source_format : str
        ``"array"``, ``"npy"``, ``"tiff"`` (one file, one or more pages) or
        ``"tiff-slices"`` (a folder with one file per slice).
    n_files : int
        Number of files read.
    notes : list of str
        What the files say about the voxel size, for information only: it is
        never taken from the files, because scanners and reconstruction programs
        can disagree.
    """

    labels: np.ndarray
    voxel_size: Optional[tuple[float, float, float]] = None
    source_path: Optional[Path] = None
    source_format: str = "array"
    n_files: int = 1
    notes: list[str] = field(default_factory=list)


def _natural_key(path: Path):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def label_files(folder: str | Path) -> list[Path]:
    """TIFF files of a folder of slices, in natural order (slice_2 before slice_10)."""
    folder = Path(folder)
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in (".tif", ".tiff")]
    return sorted(files, key=_natural_key)


def _tiff_notes(path: Path) -> list[str]:
    """What the TIFF tags say about the pixel size (information only)."""
    tifffile = _require("tifffile")
    notes = []
    try:
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            tags = page.tags
            unit = tags.get("ResolutionUnit")
            xres = tags.get("XResolution")
            if xres is not None and unit is not None and int(unit.value) in (2, 3):
                numerator, denominator = xres.value
                if numerator:
                    per = {2: 25.4, 3: 10.0}[int(unit.value)]  # mm per inch or per cm
                    pixel = per * denominator / numerator
                    notes.append(f"TIFF resolution tags give a pixel size of {pixel:.6g} mm "
                                 "(x, y; not used: give voxel_size explicitly)")
            description = page.description or ""
            if tif.is_imagej and "spacing=" in description:
                spacing = re.search(r"spacing=([0-9.eE+-]+)", description)
                unit_text = re.search(r"unit=(\S+)", description)
                if spacing:
                    notes.append(f"ImageJ metadata give a slice spacing of {spacing.group(1)} "
                                 f"{unit_text.group(1) if unit_text else ''}".rstrip()
                                 + " (not used: give voxel_size explicitly)")
    except Exception:  # metadata are optional; reading the pixels decides
        pass
    return notes


def _as_labels(array: np.ndarray, name: str) -> np.ndarray:
    """Check that ``array`` is a 3D integer label image; integral floats are converted."""
    array = np.asarray(array)
    if array.ndim == 2:
        array = array[None]
    if array.ndim != 3:
        raise ValueError(f"{name}: a labelled image must be 3D (z, y, x), got shape {array.shape}")
    if array.dtype == bool:
        return array.astype(np.uint8)
    if np.issubdtype(array.dtype, np.floating):
        # Some tools save label maps as 32-bit float images.
        if not np.all(np.isfinite(array)) or np.any(np.mod(array, 1) != 0):
            raise ValueError(f"{name}: a labelled image must contain integers (one per grain, "
                             "0 for the background), not grey values")
        top = float(array.max(initial=0))
        array = array.astype(np.uint32 if top < 2 ** 32 else np.int64)
    elif not np.issubdtype(array.dtype, np.integer):
        raise ValueError(f"{name}: unsupported data type {array.dtype} for a labelled image")
    if array.size and np.issubdtype(array.dtype, np.signedinteger) and array.min() < 0:
        raise ValueError(f"{name}: labels must not be negative (for a greyscale scan, give its "
                         "grey-level classes: --class, or the Scan page)")
    return array


def _check_not_greyscale(labels: np.ndarray, name: str) -> None:
    """Reject a greyscale scan given by mistake (``labels``: an integer image, z first).

    In a label image, neighbouring foreground voxels nearly always have the same
    value, each value forms one region of a slice (or a few), and no value is
    negative. In a scan, neighbouring voxels mostly differ; an 8-bit scan has so
    few grey values that, if smooth or little noisy, its neighbours are often
    equal, but each grey value is still scattered over many specks.
    """
    step = max(1, labels.shape[0] // 16)
    slices = labels[::step]

    def greyscale(reason):
        return ValueError(
            f"{name}: this looks like a greyscale scan, not a labelled image ({reason}). Give "
            "its grey-level classes (--class, or the Scan page) to segment it, or segment it "
            "elsewhere so that each grain has one integer label and the background is 0 (see "
            "'From CT to pySHAPE' in the README).")

    if slices.size and slices.min() < 0:
        raise greyscale("it has negative values")
    a = slices[:, :, :-1]
    b = slices[:, :, 1:]
    foreground = (a != 0) & (b != 0)
    count = int(foreground.sum())
    if count < 1000:
        return
    differ = int(((a != b) & foreground).sum())
    if differ > 0.5 * count:
        raise greyscale(f"{differ / count:.0%} of neighbouring voxels differ")
    # Regions of equal value per distinct value, slice by slice: about 1 for labels, above
    # 10 for scans. With few values per slice, as in a binary mask or an image of a few
    # grains, many regions are a scan only if they are specks (a very flat 8-bit scan).
    measure = _require("skimage.measure")
    values = regions = area = 0
    for image in slices:
        present = np.unique(image)
        values += int(np.count_nonzero(present))
        regions += int(measure.label(image, background=0, connectivity=1).max())
        area += int(np.count_nonzero(image))
    if regions > 4 * values and (values >= 8 * len(slices) or area < 20 * regions):
        raise greyscale(f"each value is scattered over {regions / values:.0f} separate regions "
                        "of a slice on average")


Crop = Sequence[Optional[slice]]


class VolumeSource:
    """A 3D image on disk, read lazily: a ``.npy`` file, a TIFF file (one or more
    pages) or a folder of TIFF slices (one file per slice, in natural order).

    ``shape`` is ``(z, y, x)``. :meth:`read` loads the whole volume or a crop;
    :meth:`section` and :meth:`sample` read only what a preview or a histogram
    needs, so that large scans can be inspected before choosing a region.

    Parameters
    ----------
    path : str or Path
        The file or folder.

    Raises
    ------
    ValueError
        For a folder without TIFF files, slices that are not 2D or differ in
        shape or type, an unsupported file, or an image that is not 3D.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.notes: list[str] = []
        if self.path.is_dir():
            self.files = label_files(self.path)
            if not self.files:
                raise ValueError(f"{self.path}: no .tif or .tiff files")
            tifffile = _require("tifffile")
            with tifffile.TiffFile(self.files[0]) as tif:
                page = tif.pages[0]
                if len(page.shape) != 2:
                    raise ValueError(f"{self.files[0].name}: each slice must be a 2D image, "
                                     f"got shape {page.shape}")
                self.shape = (len(self.files), *page.shape)
                self.dtype = np.dtype(page.dtype)
            self.format = "tiff-slices"
            self.notes = _tiff_notes(self.files[0])
        elif self.path.suffix.lower() == ".npy":
            self.files = [self.path]
            array = np.load(self.path, mmap_mode="r", allow_pickle=False)
            self.shape = (1, *array.shape) if array.ndim == 2 else tuple(array.shape)
            self.dtype = array.dtype
            self.format = "npy"
        elif self.path.suffix.lower() in (".tif", ".tiff"):
            tifffile = _require("tifffile")
            self.files = [self.path]
            with tifffile.TiffFile(self.path) as tif:
                series = tif.series[0]
                shape = tuple(series.shape)
                self.dtype = np.dtype(series.dtype)
            self.shape = (1, *shape) if len(shape) == 2 else shape
            self.format = "tiff"
            self.notes = _tiff_notes(self.path)
        else:
            raise ValueError(f"{self.path}: expected a .npy file, a .tif/.tiff file or a folder "
                             "of TIFF slices")
        if len(self.shape) != 3:
            raise ValueError(f"{self.path.name}: expected a 3D image, got shape {self.shape}")

    def _crop(self, crop: Optional[Crop]) -> tuple[slice, slice, slice]:
        crop = list(crop or (None, None, None)) + [None] * 3
        out = []
        for s, n in zip(crop[:3], self.shape):
            start, stop, _ = (s or slice(None)).indices(n)
            if stop <= start:
                raise ValueError(f"empty crop {s} for an axis of length {n}")
            out.append(slice(start, stop))
        return tuple(out)

    def _slice(self, z: int) -> np.ndarray:
        """One full z slice."""
        if self.format == "tiff-slices":
            tifffile = _require("tifffile")
            image = np.asarray(tifffile.imread(self.files[z]))
            if image.shape != self.shape[1:] or image.dtype != self.dtype:
                raise ValueError(f"{self.files[z].name}: shape {image.shape} and type {image.dtype} "
                                 f"differ from the first slice ({self.shape[1:]}, {self.dtype})")
            return image
        if self.format == "npy":
            array = np.load(self.path, mmap_mode="r", allow_pickle=False)
            return np.asarray(array if array.ndim == 2 else array[z])
        tifffile = _require("tifffile")
        return np.asarray(tifffile.imread(self.path, key=z) if self.shape[0] > 1
                          else tifffile.imread(self.path))

    def read(self, crop: Optional[Crop] = None) -> np.ndarray:
        """The volume, or the crop ``(z, y, x)`` of slices, as an array."""
        zs, ys, xs = self._crop(crop)
        if self.format == "npy":
            array = np.load(self.path, mmap_mode="r", allow_pickle=False)
            array = array[None] if array.ndim == 2 else array
            return np.array(array[zs, ys, xs])
        out = np.empty((zs.stop - zs.start, ys.stop - ys.start, xs.stop - xs.start),
                       dtype=self.dtype)
        for i, z in enumerate(range(zs.start, zs.stop)):
            out[i] = self._slice(z)[ys, xs]
        return out

    def section(self, axis: str, index: int, step: int = 1) -> np.ndarray:
        """A 2D section through the volume (``axis`` "z", "y" or "x"), every ``step``-th voxel."""
        nz, ny, nx = self.shape
        if axis == "z":
            return self._slice(int(np.clip(index, 0, nz - 1)))[::step, ::step]
        if axis not in ("y", "x"):
            raise ValueError("axis must be 'z', 'y' or 'x'")
        rows = []
        for z in range(0, nz, step):
            image = self._slice(z)
            rows.append(image[int(np.clip(index, 0, ny - 1)), ::step] if axis == "y"
                        else image[::step, int(np.clip(index, 0, nx - 1))])
        return np.stack(rows)

    def sample(self, max_slices: int = 16, step: int = 2) -> np.ndarray:
        """Grey values of up to ``max_slices`` evenly spaced slices (for a histogram)."""
        indices = np.unique(np.linspace(0, self.shape[0] - 1, min(max_slices, self.shape[0]))
                            .astype(int))
        return np.concatenate([self._slice(int(z))[::step, ::step].ravel() for z in indices])


def load_labels(path: str | Path, *, voxel_size: Optional[VoxelSize] = None,
                crop: Optional[Crop] = None) -> LabelImage:
    """Read a labelled image: a ``.npy`` file, a TIFF file (one or more pages) or a
    folder of TIFF slices (one file per slice, in natural order of their names).

    The voxel size is never read from the files, whose metadata are reported in
    ``notes``. A greyscale scan given by mistake is rejected.

    Parameters
    ----------
    path : str or Path
        A ``.npy`` file, a TIFF file (one or more pages) or a folder of TIFF
        slices (one file per slice, in natural order of their names).
    voxel_size : float or (dx, dy, dz), optional
        Stored with the image, in the input units.
    crop : tuple of slice, optional
        ``(z, y, x)`` slices; only those voxels are read (default: all).

    Returns
    -------
    LabelImage
        The labels, indexed ``(z, y, x)``, and where they came from.

    Raises
    ------
    ValueError
        For an unreadable or non-3D image, a greyscale image, an empty crop, or
        an invalid ``voxel_size``.
    """
    source = VolumeSource(path)
    labels = _as_labels(source.read(crop), source.path.name)
    _check_not_greyscale(labels, source.path.name)
    return LabelImage(labels, _voxel_size(voxel_size), source.path, source.format,
                      len(source.files), source.notes)


def load_scan(path: str | Path, *, crop: Optional[Crop] = None) -> np.ndarray:
    """Read a greyscale scan (or a crop of it) in the same formats as :func:`load_labels`.

    Parameters
    ----------
    path : str or Path
        A ``.npy`` file, a TIFF file (one or more pages) or a folder of TIFF
        slices (one file per slice, in natural order of their names).
    crop : tuple of slice, optional
        ``(z, y, x)`` slices; only those voxels are read (default: all).

    Returns
    -------
    ndarray
        The grey values, indexed ``(z, y, x)``, in the type of the file.

    Raises
    ------
    ValueError
        For an unreadable or non-3D image, or an empty crop.
    """
    return VolumeSource(path).read(crop)


@dataclass
class GrainResult:
    """One label of a labelled image.

    Attributes
    ----------
    label : int
        The label.
    n_voxels : int
        Its number of voxels.
    voxels_across : float
        Diameter of the sphere with the grain's voxel volume, in voxels.
    touches_border : bool
        Whether the grain touches the image border (it may be truncated).
    n_parts : int
        Separate (face-connected) parts: more than one usually means a
        segmentation problem.
    result : AnalysisResult or None
        The analysis of its mesh, or None when the grain was skipped or failed.
    error : str or None
        Why the grain failed.
    skipped : str or None
        Why the grain was skipped.
    stl_path : Path or None
        Its STL file, when ``stl_dir`` was given.
    nodes, faces : ndarray or None
        Its mesh, only with ``keep_meshes=True``.
    """

    label: int
    n_voxels: int
    voxels_across: float
    touches_border: bool
    n_parts: int = 1
    result: Optional[AnalysisResult] = None
    error: Optional[str] = None
    skipped: Optional[str] = None
    stl_path: Optional[Path] = None
    nodes: Optional[np.ndarray] = None
    faces: Optional[np.ndarray] = None

    @property
    def ok(self) -> bool:
        return self.result is not None


def min_voxels_across(meshing: str = "mask", smoothing: int = 0) -> float:
    """Size (equivalent diameter, in voxels) below which a grain gets a resolution warning.

    From the validation study of issue #43 (``validation/results/voxel_min_across.json``):
    from this size the volume was within 2 % and S, I, L within 5 %. ``smoothing`` is
    the number of Taubin passes applied before the analysis: 20 passes lower the limit
    of the mask from 50 to 30 voxels, while smoothing the grey surface raises its limit
    from 20 to 30. Smoothing of the blurred mask was not measured; its limit is kept.
    """
    if meshing not in MIN_VOXELS_ACROSS_BY_MESHING:
        raise ValueError(f"Unknown meshing '{meshing}'. Choose one of: {', '.join(MESHING_METHODS)}")
    if smoothing > 0:
        if meshing == "grey":
            return MIN_VOXELS_ACROSS_SMOOTHED["grey"][0][1]
        for passes, limit in MIN_VOXELS_ACROSS_SMOOTHED.get(meshing, ()):
            if smoothing >= passes:
                return limit
    return MIN_VOXELS_ACROSS_BY_MESHING[meshing]


def meshing_description(meshing: str = "mask", blur_sigma: float = BLUR_SIGMA) -> str:
    """How grains are meshed, for results, CSV files and reports."""
    if meshing == "mask":
        return MESHING_DESCRIPTION
    if meshing == "blur":
        return (f"marching cubes (Lewiner) at level 0.5 of the label mask blurred by a Gaussian "
                f"of sigma {blur_sigma:g} voxels")
    if meshing == "grey":
        return ("marching cubes (Lewiner) of the grey values at the grain's surface level, within "
                "one voxel of the label; label boundary at contacts with other grains")
    raise ValueError(f"Unknown meshing '{meshing}'. Choose one of: {', '.join(MESHING_METHODS)}")


def _mesh_field(field: np.ndarray, level: float, pad: int, voxel_size: VoxelSize,
                origin: Sequence[int]) -> tuple[np.ndarray, np.ndarray]:
    """Marching cubes of ``field`` (z, y, x) at ``level``, already padded by ``pad``.

    Values exactly at the level (common with integer grey values and an integer
    threshold) would give zero-area triangles, which marching cubes drops,
    leaving holes; they are moved just below the level (by 1e-4 of the range).
    """
    measure = _require("skimage.measure")
    dx, dy, dz = _voxel_size(voxel_size)
    exact = field == level
    if exact.any():
        span = float(field.max() - field.min()) or 1.0
        field = np.where(exact, field.dtype.type(level - 1e-4 * span), field)
    verts, faces, _, _ = measure.marching_cubes(
        field, level=level, spacing=(dz, dy, dx), allow_degenerate=False, method="lewiner")
    verts = verts + (np.asarray(origin, dtype=float) - pad) * (dz, dy, dx)
    nodes = verts[:, ::-1].copy()  # (z, y, x) -> (x, y, z): an odd permutation
    faces = np.ascontiguousarray(faces[:, ::-1], dtype=np.int64)  # keeps the winding outward
    tri = nodes[faces] - nodes.mean(axis=0)
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()
    if signed < 0:
        faces = faces[:, ::-1].copy()
    return nodes, faces


def mesh_label(mask: np.ndarray, voxel_size: VoxelSize, origin: Sequence[int] = (0, 0, 0),
               *, blur: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Closed, outward-oriented triangle mesh of a boolean mask indexed (z, y, x).

    The mask is padded, so the surface is closed also where the grain touches
    the edge of the crop.

    Parameters
    ----------
    mask : ndarray of bool
        The grain, indexed ``(z, y, x)``.
    voxel_size : float or (dx, dy, dz)
        Scales the vertices.
    origin : sequence of int, default (0, 0, 0)
        ``(z, y, x)`` index of ``mask[0, 0, 0]`` in the full image.
    blur : float, default 0.0
        If > 0, blur the mask with a Gaussian of that sigma (in voxels) before
        meshing it at level 0.5.

    Returns
    -------
    nodes : (N, 3) ndarray of float
        Vertices as (x, y, z) coordinates scaled by ``voxel_size``.
    faces : (M, 3) ndarray of int
        Outward-oriented triangles.

    Raises
    ------
    ValueError
        If ``blur`` is negative.
    """
    if blur < 0:
        raise ValueError("blur is a Gaussian sigma in voxels: 0 or more")
    pad = 1 + (int(np.ceil(3 * blur)) if blur > 0 else 0)
    padded = np.pad(np.asarray(mask, dtype=np.float32), pad)
    if blur > 0:
        ndimage = _require("scipy.ndimage")
        padded = ndimage.gaussian_filter(padded, blur)
    return _mesh_field(padded, 0.5, pad, voxel_size, origin)


def mesh_grey(grey: np.ndarray, level: float, voxel_size: VoxelSize,
              origin: Sequence[int] = (0, 0, 0), *, allowed: Optional[np.ndarray] = None,
              contrast: Optional[float] = None) -> tuple[np.ndarray, np.ndarray]:
    """Mesh of the grey values ``grey`` (z, y, x) at ``level`` (greyscale meshing).

    Where the grain faces a pore, the surface then lies where the grey values
    cross the level, with sub-voxel accuracy.

    Parameters
    ----------
    grey : ndarray
        Grey values indexed ``(z, y, x)``, e.g. the crop around one grain.
    level : float
        The grey value of the surface.
    voxel_size : float or (dx, dy, dz)
        Scales the vertices.
    origin : sequence of int, default (0, 0, 0)
        ``(z, y, x)`` index of ``grey[0, 0, 0]`` in the full image.
    allowed : ndarray of bool, optional
        Same shape as ``grey``; limits the grain. Outside it (e.g. other grains,
        ignored voxels, or more than one voxel from the label) the grey value is
        set to at most ``level - contrast``, so that the surface follows the
        boundary of ``allowed`` there; inside it the grey values are unchanged.
    contrast : float, optional
        The grain's grey value above the level; the surface then lies about
        half-way between voxel centres along the boundary of ``allowed``.
        Default: the largest one.

    Returns
    -------
    nodes : (N, 3) ndarray of float
        Vertices as (x, y, z) coordinates scaled by ``voxel_size``.
    faces : (M, 3) ndarray of int
        Outward-oriented triangles.

    Raises
    ------
    ValueError
        If ``allowed`` does not have the shape of ``grey``.
    """
    field = np.asarray(grey, dtype=np.float32) - np.float32(level)
    if allowed is not None:
        allowed = np.asarray(allowed, dtype=bool)
        if allowed.shape != field.shape:
            raise ValueError("allowed must have the shape of the grey values")
        if contrast is None:
            contrast = float(field[allowed].max()) if allowed.any() else 1.0
        contrast = max(float(contrast), 1e-6)
        field = np.where(allowed, field, np.minimum(field, np.float32(-contrast)))
    low = float(min(field.min(), 0.0)) - 1.0
    return _mesh_field(np.pad(field, 1, constant_values=low), 0.0, 1, voxel_size, origin)


def _check_meshing(meshing, blur_sigma, scan, grey_settings, shape) -> None:
    """ValueError unless the meshing options can mesh labels of ``shape``."""
    meshing_description(meshing, blur_sigma)  # known method
    if meshing == "blur" and not blur_sigma > 0:
        raise ValueError("blur_sigma must be positive")
    if meshing == "grey":
        if scan is None:
            raise ValueError("meshing='grey' needs the greyscale scan (scan=); a Segmentation "
                             "keeps the grey settings but not the scan")
        if not grey_settings or grey_settings.get("threshold") is None:
            raise ValueError("meshing='grey' needs the grey level of the grain surfaces: "
                             "grey_settings={'threshold': ...}, or a Segmentation")
        if isinstance(scan, np.ndarray) and scan.shape != shape:
            raise ValueError("scan must have the shape of the labels")


def _grain_task(array, label, box, mask, meshing, blur_sigma, scan, grey_settings, ignored):
    """Meshing task of one grain (see :func:`_mesh_task`) and the origin of its voxels."""
    if meshing == "mask":
        return ("mask", mask), [s.start for s in box]
    if meshing == "blur":
        return ("blur", mask, blur_sigma), [s.start for s in box]
    # Grey values, level and allowed voxels of the grain.
    ndimage = _require("scipy.ndimage")
    from .segment import _level

    sigma = float(grey_settings.get("smooth_sigma") or 0.0)
    grown = tuple(slice(max(s.start - 2, 0), min(s.stop + 2, n)) for s, n in zip(box, array.shape))
    extra = int(np.ceil(4 * sigma)) + 1 if sigma > 0 else 0
    wide = tuple(slice(max(g.start - extra, 0), min(g.stop + extra, n))
                 for g, n in zip(grown, array.shape))
    grey = scan[wide] if isinstance(scan, np.ndarray) else scan(wide)
    grey = np.asarray(grey, dtype=np.float32)
    if sigma > 0:
        grey = ndimage.gaussian_filter(grey, sigma)
    grey = grey[tuple(slice(g.start - w.start, g.stop - w.start) for g, w in zip(grown, wide))]
    local = array[grown]
    own = local == label
    allowed = ndimage.binary_dilation(own) & ((local == 0) | own)
    if ignored is not None:
        allowed &= ~ignored[grown]
    interior = ndimage.binary_erosion(own)
    median = float(np.median(grey[interior if interior.any() else own]))
    threshold = float(grey_settings["threshold"])
    level = _level(threshold, grey_settings.get("background"), median,
                   bool(grey_settings.get("refine_levels", False)))
    level = threshold if level is None else level
    return ("grey", grey, level, allowed, max(median - level, 1e-6)), [g.start for g in grown]


def _mesh_task(task, size, origin):
    """Mesh of one grain from its meshing task (see analyze_labels)."""
    kind = task[0]
    if kind == "mask":
        return mesh_label(task[1], size, origin)
    if kind == "blur":
        return mesh_label(task[1], size, origin, blur=task[2])
    _, grey, level, allowed, contrast = task
    return mesh_grey(grey, level, size, origin, allowed=allowed, contrast=contrast)


def export_meshes(labels, voxel_size: VoxelSize, stl_dir: str | Path, *, prefix: str = "grain_",
                  label_classes: Optional[dict[int, str]] = None, min_voxels: int = 1, exclude_border: bool = False,
                  progress: Optional[Callable[[int, int], None]] = None, meshing: str = "mask",
                  blur_sigma: float = BLUR_SIGMA, scan=None, grey_settings: Optional[dict] = None,
                  ignored: Optional[np.ndarray] = None) -> list[dict]:
    """Write the mesh of every grain as ``<prefix><label>.stl``, without analysing it.

    The label is padded with zeros to at least four digits (``grain_0001.stl``).

    The meshes are those :func:`analyze_labels` would write with the same
    ``meshing``, ``blur_sigma``, ``scan``, ``grey_settings`` and ``ignored``
    (same names, same coordinates), so a segmentation can be checked, or passed
    to another program, before the analysis. As there, Taubin smoothing is not
    applied to the files. ``labels`` is a label array or a
    :class:`pyshape.segment.Segmentation` (which brings its classes, ignored
    voxels and grey settings). Returns one record per grain: label, class,
    voxel count, border flag and file name (None when skipped).
    """
    ndimage = _require("scipy.ndimage")
    from .io import write_stl

    if hasattr(labels, "label_classes"):  # a Segmentation
        label_classes = labels.label_classes if label_classes is None else label_classes
        if ignored is None:
            ignored = getattr(labels, "ignored", None)
        if grey_settings is None:
            grey_settings = getattr(labels, "settings", None)
        labels = labels.labels
    label_classes = label_classes or {}
    array = _as_labels(labels, "labels")
    size = _voxel_size(voxel_size)
    if size is None:
        raise ValueError("voxel_size is required: one number or (dx, dy, dz), in the input units")
    _check_meshing(meshing, blur_sigma, scan, grey_settings, array.shape)
    stl_dir = Path(stl_dir)
    stl_dir.mkdir(parents=True, exist_ok=True)
    objects = ndimage.find_objects(array)
    present = [index + 1 for index, box in enumerate(objects) if box is not None]
    width = max(4, len(str(max(present, default=0))))
    out = []
    for done, label in enumerate(present, 1):
        box = objects[label - 1]
        mask = array[box] == label
        n_voxels = int(mask.sum())
        touches = any(s.start == 0 or s.stop == n for s, n in zip(box, array.shape))
        record = {"label": label, "class": label_classes.get(label, ""), "n_voxels": n_voxels,
                  "touches_border": touches, "stl": None, "skipped": None, "error": None}
        if n_voxels < min_voxels:
            record["skipped"] = f"fewer than {min_voxels} voxels"
        elif exclude_border and touches:
            record["skipped"] = "touches the image border (may be truncated)"
        else:
            try:
                task, origin = _grain_task(array, label, box, mask, meshing, blur_sigma, scan,
                                           grey_settings, ignored)
                nodes, faces = _mesh_task(task, size, origin)
                name = f"{prefix}{label:0{width}d}.stl"
                write_stl(stl_dir / name, nodes, faces, name=f"label {label}")
                record["stl"] = name
            except Exception as exc:  # one bad grain must not stop the others
                record["error"] = f"{type(exc).__name__}: {exc}"
        out.append(record)
        if progress is not None:
            progress(done, len(present))
    return out


def default_workers() -> int:
    """Processes for the analysis of many grains: all the cores but one."""
    import os

    return max(1, (os.cpu_count() or 2) - 1)


def _mesh_and_analyse(task, size, origin, options, stl_path, label, keep_meshes):
    """Mesh one grain and analyse it (run in a worker process when there are several)."""
    nodes, faces = _mesh_task(task, size, origin)
    result = analyze_mesh(nodes, faces, **options)
    if stl_path is not None:
        from .io import write_stl

        write_stl(stl_path, nodes, faces, name=f"label {label}")
    return result, (nodes if keep_meshes else None), (faces if keep_meshes else None), stl_path


def analyze_labels(
    labels: LabelImage | np.ndarray, voxel_size: Optional[VoxelSize] = None, *,
    units: str = "as-is", output_units: str = "m", axes: str = "pca", cavities: str = "fill",
    convex_hull: bool = False, classification: str = "angelidakis",
    label_ids: Optional[Iterable[int]] = None, min_voxels: int = 1,
    exclude_border: bool = False, stl_dir: Optional[str | Path] = None, prefix: str = "grain_",
    keep_meshes: bool = False, source_name: Optional[str] = None,
    label_classes: Optional[dict[int, str]] = None, ignored: Optional[np.ndarray] = None,
    progress: Optional[Callable[[int, int, GrainResult], None]] = None, workers: int = 1,
    meshing: str = "mask", blur_sigma: float = BLUR_SIGMA, scan=None,
    grey_settings: Optional[dict] = None, smoothing: int = 0,
) -> list[GrainResult]:
    """Mesh and analyse every grain (nonzero label) of a labelled image.

    Errors of one grain are recorded in its :class:`GrainResult`, not raised. A
    grain touching the image border (which may be truncated) gets a warning
    unless ``exclude_border`` skips it. ``labels`` may also be a
    :class:`pyshape.segment.Segmentation`; its ``label_classes`` and ``ignored``
    are then used, as when given explicitly: each grain records its class, and a
    grain next to ignored voxels gets a warning, because it may be cut by what
    was ignored.

    Parameters
    ----------
    labels : LabelImage, Segmentation or ndarray
        Integer labels indexed ``(z, y, x)``; 0 is not a grain.
    voxel_size : float or (dx, dy, dz), optional
        In ``units``; taken from a :class:`LabelImage` when not given.
    units, output_units, axes, cavities, convex_hull, classification
        As in :func:`pyshape.analyze_mesh`; they apply to every grain.
    label_ids : iterable of int, optional
        Analyse only these labels (default: all).
    min_voxels : int, default 1
        Skip grains with fewer voxels.
    exclude_border : bool, default False
        Skip grains touching the image border.
    stl_dir : str or Path, optional
        Write each grain's mesh there as ``<prefix><label>.stl``, the label
        padded with zeros to at least four digits (``grain_0001.stl``), as
        meshed, before any ``smoothing``.
    prefix : str, default "grain_"
        Start of the STL file names.
    keep_meshes : bool, default False
        Keep each grain's mesh in ``GrainResult.nodes`` and ``faces``.
    source_name : str, optional
        Name of the source recorded in each result.
    label_classes : dict of int to str, optional
        Class name of each label.
    ignored : ndarray of bool, optional
        Voxels of ignore classes (same shape as the labels).
    progress : callable, optional
        ``progress(done, total, grain)`` is called after each grain.
    workers : int, default 1
        If > 1, mesh and analyse the grains in that many processes (the results
        and their order are the same); see :func:`default_workers`.
    meshing : {"mask", "blur", "grey"}, default "mask"
        ``"mask"`` meshes the label mask; ``"blur"`` blurs the mask with a
        Gaussian of ``blur_sigma`` voxels first; ``"grey"`` meshes the greyscale
        ``scan`` at each grain's surface level (see :func:`mesh_grey`).
    blur_sigma : float, default 0.7
        Gaussian sigma in voxels for ``meshing="blur"`` (> 0).
    scan : ndarray or callable, optional
        For ``meshing="grey"``: an array with the shape of the labels, or a
        function that returns the grey values of a ``(z, y, x)`` tuple of slices
        of the labels.
    grey_settings : dict, optional
        For ``meshing="grey"``: ``threshold`` and optionally ``background``,
        ``refine_levels`` and ``smooth_sigma`` (the Gaussian applied to the grey
        values, as in the segmentation). The level is that of the segmentation:
        the threshold, or half-way between the background and the grain's median
        grey value when the segmentation refined the levels. Taken from a
        :class:`~pyshape.segment.Segmentation`; a labelled image from elsewhere
        needs at least the threshold.
    smoothing : int, default 0
        Taubin passes before the analysis, as in :func:`pyshape.analyze_mesh`.

    Returns
    -------
    list of GrainResult
        One per label, in label order.

    Raises
    ------
    ValueError
        For a missing or invalid ``voxel_size``, ``min_voxels`` < 1, labels not
        in the image, or invalid meshing settings (e.g. ``"grey"`` without a
        scan or a threshold).
    """
    ndimage = _require("scipy.ndimage")
    skimage = _require("skimage")
    from .analysis import check_smoothing

    smoothing = check_smoothing(smoothing)
    description = meshing_description(meshing, blur_sigma)
    if meshing == "blur" and not blur_sigma > 0:
        raise ValueError("blur_sigma must be positive")
    if hasattr(labels, "label_classes") and hasattr(labels, "ignored"):  # a Segmentation
        label_classes = labels.label_classes if label_classes is None else label_classes
        ignored = labels.ignored if ignored is None else ignored
        if grey_settings is None:
            grey_settings = labels.settings
        labels = labels.labels
    if isinstance(labels, LabelImage):
        image = labels
        if voxel_size is None:
            voxel_size = image.voxel_size
        if source_name is None and image.source_path is not None:
            source_name = image.source_path.name
        array = image.labels
    else:
        array = _as_labels(labels, source_name or "labels")
    size = _voxel_size(voxel_size)
    if size is None:
        raise ValueError("voxel_size is required: one number or (dx, dy, dz), in the input units")
    if min_voxels < 1:
        raise ValueError("min_voxels must be at least 1")
    check_classification(classification)
    objects = ndimage.find_objects(array)
    present = [index + 1 for index, box in enumerate(objects) if box is not None]
    if label_ids is not None:
        wanted = {int(v) for v in label_ids}
        missing = sorted(wanted - set(present))
        if missing:
            raise ValueError(f"labels not in the image: {missing[:10]}")
        present = [v for v in present if v in wanted]
    width = max(4, len(str(max(present, default=0))))
    if stl_dir is not None:
        stl_dir = Path(stl_dir)
        stl_dir.mkdir(parents=True, exist_ok=True)
    _check_meshing(meshing, blur_sigma, scan, grey_settings, array.shape)
    details_common = {
        "voxel_size": " ".join(f"{v:.9g}" for v in size),
        "meshing": description,
    }
    min_across = min_voxels_across(meshing, smoothing)
    options = dict(units=units, axes=axes, output_units=output_units, cavities=cavities,
                   convex_hull=convex_hull, classification=classification, smoothing=smoothing)

    def prepared():
        """Each grain with its measurements, and the meshing task unless it is skipped."""
        for label in present:
            box = objects[label - 1]
            mask = array[box] == label
            n_voxels = int(mask.sum())
            across = float((6.0 * n_voxels / np.pi) ** (1.0 / 3.0))
            touches = any(s.start == 0 or s.stop == n for s, n in zip(box, array.shape))
            _, n_parts = ndimage.label(mask)
            grain = GrainResult(label, n_voxels, across, touches, int(n_parts))
            near_ignored = False
            if ignored is not None:
                grown = tuple(slice(max(s.start - 1, 0), min(s.stop + 1, n))
                              for s, n in zip(box, array.shape))
                inner = tuple(slice(s.start - g.start, s.stop - g.start)
                              for s, g in zip(box, grown))
                around = np.zeros([g.stop - g.start for g in grown], dtype=bool)
                around[inner] = mask
                around = ndimage.binary_dilation(around)
                near_ignored = bool(np.any(around & ignored[grown]))
            task = None
            if n_voxels < min_voxels:
                grain.skipped = f"fewer than {min_voxels} voxels"
            elif exclude_border and touches:
                grain.skipped = "touches the image border (may be truncated)"
            else:
                stl_path = None if stl_dir is None else stl_dir / f"{prefix}{label:0{width}d}.stl"
                mesh, origin = _grain_task(array, label, box, mask, meshing, blur_sigma, scan,
                                           grey_settings, ignored)
                task = (mesh, size, origin, options, stl_path, label, keep_meshes)
            yield grain, near_ignored, task

    def finish(grain, near_ignored, outcome):
        """Warnings and details of an analysed grain (in this process)."""
        if isinstance(outcome, BaseException):
            grain.error = f"{type(outcome).__name__}: {outcome}"
            return
        result, nodes, faces, stl_path = outcome
        result.source_name = source_name
        result.reader = READER_LABELS
        result.reader_version = f"scikit-image {skimage.__version__}"
        result.source_details = {
            "label": grain.label,
            **({"class": label_classes.get(grain.label, "")} if label_classes else {}),
            **details_common, "n_voxels": grain.n_voxels,
            "voxels_across": round(grain.voxels_across, 2), "touches_border": grain.touches_border,
            "n_parts": grain.n_parts,
            **({"touches_ignored": near_ignored} if ignored is not None else {}),
        }
        if grain.touches_border:
            result.warnings.append("the grain touches the image border and may be truncated")
        if grain.voxels_across < min_across:
            result.warnings.append(
                f"only {grain.voxels_across:.1f} voxels across (equivalent diameter), fewer than "
                f"{min_across:g}: with this meshing"
                f"{f' and {smoothing} smoothing passes' if smoothing else ''} the volume may be "
                "off by more than 2 % and "
                "S, I, L by more than 5 % (validation study, issue #43)")
        if near_ignored:
            result.warnings.append("the grain touches voxels of an ignored class and may be cut "
                                   "by them")
        if grain.n_parts > 1:
            result.warnings.append(
                f"the label has {grain.n_parts} separate parts, analysed together; check the "
                "segmentation")
        grain.result = result
        grain.stl_path = stl_path
        if keep_meshes:
            grain.nodes, grain.faces = nodes, faces

    grains: list[GrainResult] = []

    def done_one(grain, near_ignored, outcome):
        if outcome is not None:
            finish(grain, near_ignored, outcome)
        grains.append(grain)
        if progress is not None:
            progress(len(grains), len(present), grain)

    workers = min(max(1, int(workers or 1)), max(1, len(present) // 4))  # a pool pays off for many grains
    if workers == 1:
        for grain, near_ignored, task in prepared():
            outcome = None
            if task is not None:
                try:
                    outcome = _mesh_and_analyse(*task)
                except Exception as exc:  # one bad grain must not stop the others
                    outcome = exc
            done_one(grain, near_ignored, outcome)
        return grains

    # Several processes: the grains are read here, meshed and analysed by the workers, and
    # finished here in their order; a bounded queue keeps few masks in memory.
    from collections import deque
    from concurrent.futures import ProcessPoolExecutor

    from concurrent.futures.process import BrokenProcessPool

    executor = ProcessPoolExecutor(max_workers=workers)
    queue: deque = deque()

    def drain(limit):
        while len(queue) > limit:
            grain, near_ignored, future, task = queue.popleft()
            outcome = None
            if future is not None:
                exc = future.exception()
                if isinstance(exc, BrokenProcessPool):  # workers could not start: do it here
                    try:
                        exc, outcome = None, _mesh_and_analyse(*task)
                    except Exception as error:
                        exc = error
                outcome = exc if exc is not None else (outcome or future.result())
            done_one(grain, near_ignored, outcome)

    try:
        for grain, near_ignored, task in prepared():
            queue.append((grain, near_ignored,
                          None if task is None else executor.submit(_mesh_and_analyse, *task),
                          task))
            drain(4 * workers)
        drain(0)
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
    return grains


def grain_report(grains: Sequence[GrainResult], *, source: Optional[str], voxel_size,
                 units: str, settings: dict, meshing: str = MESHING_DESCRIPTION) -> dict[str, object]:
    """JSON-compatible report of a labelled-image analysis (written with the STL files)."""
    from . import __version__

    skimage = _require("skimage")
    return {
        "pyshape_version": __version__,
        "scikit_image_version": skimage.__version__,
        "input": source,
        "voxel_size": list(_voxel_size(voxel_size)),
        "units": units,
        "meshing": meshing,
        "settings": settings,
        "grains": [
            {"label": g.label, "n_voxels": g.n_voxels, "voxels_across": round(g.voxels_across, 3),
             "touches_border": g.touches_border, "n_parts": g.n_parts,
             "n_faces": None if g.result is None else int(g.result.values["n_faces"]),
             "stl": None if g.stl_path is None else g.stl_path.name,
             "skipped": g.skipped, "error": g.error}
            for g in grains
        ],
    }


def _parse_crop(text: Optional[str]):
    """'z0:z1,y0:y1,x0:x1' (any part may be empty) -> three slices."""
    if not text:
        return None
    parts = text.split(",")
    if len(parts) != 3:
        raise ValueError("--crop takes z0:z1,y0:y1,x0:x1 (empty parts mean the whole axis)")
    crop = []
    for part in parts:
        if not part.strip():
            crop.append(None)
            continue
        start, _, stop = part.partition(":")
        crop.append(slice(int(start) if start.strip() else None, int(stop) if stop.strip() else None))
    return tuple(crop)


def _parse_class(text: str, role: str):
    from .segment import GreyClass

    name, low, high = text.rsplit(":", 2) if text.count(":") >= 2 else (None, None, None)
    if name is None:
        raise ValueError(f"'{text}': a class is NAME:LOW:HIGH, e.g. sand:24000:34000")
    return GreyClass(name, float(low), float("inf") if high.strip().lower() in ("", "inf", "max")
                     else float(high), role)


def _write_settings(path, args, source, image, segmentation, grains, choice, seconds):
    """pyshape_settings.txt of a pyshape-voxel run: scan, segmentation, analysis, result."""
    from .batch import analysis_settings, settings_text

    region = source._crop(_parse_crop(args.crop))
    sections = {"Scan": {
        "source": args.path, "kind": "greyscale scan" if segmentation else "labelled image",
        "shape (z, y, x)": " x ".join(map(str, source.shape)), "data type": source.dtype,
        "region": " ".join(f"{a} {r.start}:{r.stop}" for a, r in zip("zyx", region)),
        "voxel size (dx, dy, dz)": " ".join(f"{v:g}" for v in np.broadcast_to(
            np.asarray(args.voxel_size, dtype=float), 3)) + f" {args.units}"}}
    if segmentation:
        entries = {}
        for c in segmentation.get("classes", []):
            high = "max" if c["high"] == float("inf") else f"{c['high']:g}"
            entries[f"class {c['name']}"] = f"{c['low']:g} ... {high} ({c['role']})"
        entries.update({k: v for k, v in segmentation.items() if k not in ("classes", "blocks")})
        for key, value in (segmentation.get("blocks") or {}).items():
            entries[f"blocks: {key}"] = " ".join(map(str, value)) if isinstance(value, list) else value
        sections["Segmentation"] = entries
        sections["Segmentation result"] = {k.replace("_", " "): v
                                           for k, v in getattr(image, "counts", {}).items()}
    sections["Analysis"] = {
        **analysis_settings(units=args.units, output_units=args.output_units, axes=args.axes,
                            cavities=args.cavities, convex_hull=args.convex_hull,
                            classification=args.classification,
                            keys=None if args.keys is None else args.keys.split(","),
                            smoothing=args.smoothing),
        "meshing": meshing_description(args.meshing, args.blur_sigma),
        "min. grain voxels": args.min_voxels,
        "grains touching the border left out": args.exclude_border,
        "processes": args.workers or default_workers()}
    sections["Result"] = {
        "grains analysed": sum(1 for g in grains if g.ok),
        "grains skipped": sum(1 for g in grains if g.skipped),
        "grains failed": sum(1 for g in grains if g.error),
        "analysis seconds": round(seconds, 1), "CSV files": choice,
        "STL files": args.export_stl, "labels saved": args.save_labels}
    path.write_text(settings_text("pyshape-voxel", sections), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    """Command line: ``pyshape-voxel PATH --voxel-size D [options]``."""
    import argparse

    from .analysis import OUTPUT_UNITS, UNIT_SCALES
    from .batch import summary_csv_text
    from .bounding import AXES_METHODS
    from .preprocess import CAVITY_MODES

    parser = argparse.ArgumentParser(
        description="Mesh and analyse every grain of a 3D image: a folder of TIFF slices, a TIFF "
                    "file or a .npy file. The image is a labelled image (one integer per grain, "
                    "0 for the background) or, with --class, a greyscale scan that is segmented "
                    "first. Writes one CSV per grain.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--voxel-size", type=float, nargs="+", required=True, metavar="D",
                        help="voxel size in the input units: one value, or three (dx dy dz)")
    parser.add_argument("--units", default="as-is", choices=list(UNIT_SCALES),
                        help="units of the voxel size (default: as-is)")
    parser.add_argument("--output-units", default="m", choices=["same", *OUTPUT_UNITS],
                        help="length unit of the results (default: m; ignored for as-is)")
    parser.add_argument("--crop", help="read only z0:z1,y0:y1,x0:x1 (voxel indices; empty "
                                       "parts mean the whole axis)")
    scan = parser.add_argument_group("greyscale scans (segmentation by grey-level classes)")
    scan.add_argument("--class", dest="classes", action="append", default=[], metavar="NAME:LOW:HIGH",
                      help="a particle class: grains whose median grey value is in [LOW, HIGH]; "
                           "repeat for several densities. HIGH may be 'max'.")
    scan.add_argument("--ignore", action="append", default=[], metavar="NAME:LOW:HIGH",
                      help="an ignore class (e.g. a mineral to leave out, or the container wall)")
    scan.add_argument("--smooth", type=float, default=1.0,
                      help="Gaussian filter sigma in voxels before the classes (default: 1; 0: none)")
    scan.add_argument("--min-region", type=int, default=64,
                      help="remove specks and fill holes smaller than this, in voxels (default: 64)")
    scan.add_argument("--split", default="watershed", choices=["none", "watershed"],
                      help="separate touching grains (default: watershed)")
    scan.add_argument("--h", type=float, default=4.0,
                      help="watershed h-maxima depth in voxels; larger splits less (default: 4)")
    scan.add_argument("--memory", type=float, default=None, metavar="GB",
                      help="memory the segmentation may use; a larger region is segmented in "
                           "blocks (default: half of the free memory)")
    scan.add_argument("--segment-workers", type=int, default=1, metavar="N",
                      help="processes that segment blocks at once (default: 1). Each holds one "
                           "block, so --memory is shared: more processes mean smaller blocks "
                           "and more work in their margins; give them enough memory")
    scan.add_argument("--save-labels", action="store_true",
                      help="also write the labelled image as labels.npy")
    parser.add_argument("--axes", default="pca", choices=list(AXES_METHODS),
                        help="principal dimensions S, I, L (default: pca)")
    parser.add_argument("--cavities", default="fill", choices=list(CAVITY_MODES),
                        help="internal pores of a grain: fill (default) or keep")
    parser.add_argument("--convex-hull", action="store_true",
                        help="analyse the convex hull of each grain instead of the grain")
    parser.add_argument("--meshing", default="mask", choices=list(MESHING_METHODS),
                        help="how grains are meshed: mask (marching cubes of the label mask; "
                             "default), blur (of the mask blurred by --blur-sigma) or grey (of "
                             "the grey values at each grain's surface level; needs --class)")
    parser.add_argument("--blur-sigma", type=float, default=BLUR_SIGMA, metavar="S",
                        help=f"Gaussian sigma in voxels for --meshing blur (default: {BLUR_SIGMA})")
    parser.add_argument("--smoothing", type=int, default=0, metavar="N",
                        help="Taubin smoothing passes applied to each grain's mesh before the "
                             "analysis (default: 0, none); exported STL files are not smoothed")
    parser.add_argument("--labels", help="comma-separated label IDs to analyse (default: all)")
    parser.add_argument("--min-voxels", type=int, default=1,
                        help="skip grains with fewer voxels (default: 1)")
    parser.add_argument("--classification", default="angelidakis",
                        choices=["angelidakis", "zingg"], help="form classes of the Zingg diagram in the CSV files: angelidakis (Angelidakis et al. 2022; default) or zingg (Zingg 1935, 2/3 limits)")
    parser.add_argument("--workers", type=int, default=None,
                        help="processes that analyse the grains (default: all cores but one)")
    parser.add_argument("--exclude-border", action="store_true",
                        help="skip grains touching the image border")
    parser.add_argument("--out", type=Path,
                        help="output folder (default: <input name>_pyshape next to the input)")
    parser.add_argument("--prefix", default="grain_", help="file name prefix (default: grain_)")
    parser.add_argument("--keys", help="comma-separated metric keys (default: standard selection)")
    parser.add_argument("--csv", choices=("summary", "particles", "both"), default=None,
                        help="what to write: summary (pyshape_summary.csv, one row per grain; "
                             "default), particles (one CSV per grain) or both")
    parser.add_argument("--summary", action="store_true",
                        help="the same as --csv both (kept from earlier versions)")
    parser.add_argument("--export-stl", action="store_true",
                        help="also write one STL per grain and a JSON report")
    args = parser.parse_args(argv)
    if len(args.voxel_size) not in (1, 3):
        parser.error("--voxel-size takes one value or three (dx dy dz)")
    if args.meshing == "grey" and not args.classes:
        parser.error("--meshing grey needs a greyscale scan segmented here (--class)")
    out = args.out or args.path.parent / f"{args.path.stem if args.path.is_file() else args.path.name}_pyshape"
    temporary = []  # label files of the segmentation not asked for (--save-labels)
    try:
        crop = _parse_crop(args.crop)
        source = VolumeSource(args.path)
        for note in source.notes:
            print(f"note: {note}")
        segmentation_settings = None
        if args.classes:
            from .segment import segment_source

            classes = ([_parse_class(c, "particle") for c in args.classes]
                       + [_parse_class(c, "ignore") for c in args.ignore])
            region = source._crop(crop)
            print(f"Segmenting {' x '.join(str(r.stop - r.start) for r in region)} voxels of "
                  f"{args.path.name} ...", flush=True)
            out.mkdir(parents=True, exist_ok=True)

            def allocate(name, shape, dtype):  # on disk: the labels of a whole scan are large
                path = out / ("labels.npy" if name == "labels" and args.save_labels
                              else f".{name}_tmp.npy")
                if path.name.startswith("."):
                    temporary.append(path)
                return np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=shape)

            def show_plan(info):
                print(f"  plan: {info['text']}", flush=True)
                if info["warning"]:
                    print(f"  warning: {info['warning']}", flush=True)

            def stage(name, done, total):
                if total > 1:
                    print(f"  {name}: {done} of {total}", flush=True)

            image = segment_source(source, classes, crop=crop, voxel_size=args.voxel_size,
                                   smooth_sigma=args.smooth, min_region=args.min_region,
                                   split=args.split, h=args.h, min_voxels=args.min_voxels,
                                   memory=None if args.memory is None else args.memory * 1024 ** 3,
                                   allocate=allocate, progress=stage,
                                   workers=args.segment_workers, on_plan=show_plan)
            segmentation_settings = image.settings
            print(f"{image.n_grains} grains: " + ", ".join(
                f"{k} {v}" for k, v in image.counts.items()), flush=True)
            label_array = image.labels
        elif args.ignore:
            parser.error("--ignore needs at least one --class")
        else:
            image = load_labels(args.path, voxel_size=args.voxel_size, crop=crop)
            label_array = image.labels
    except (ValueError, ImportError, OSError) as exc:
        parser.error(str(exc))
    out.mkdir(parents=True, exist_ok=True)
    if args.save_labels and not isinstance(label_array, np.memmap):
        np.save(out / "labels.npy", label_array)
    keys = None if args.keys is None else args.keys.split(",")
    width = max(4, len(str(int(label_array.max(initial=0)))))

    def report(done: int, total: int, grain: GrainResult) -> None:
        state = ("skipped: " + grain.skipped if grain.skipped else
                 "FAILED: " + grain.error if grain.error else
                 f"{grain.voxels_across:.0f} voxels across")
        print(f"[{done}/{total}] label {grain.label}: {state}", flush=True)

    scan_reader = None
    if args.meshing == "grey":
        region = source._crop(crop)

        def scan_reader(box):  # grey values of a box of the labels, read from the file
            return source.read(tuple(slice(r.start + b.start, r.start + b.stop)
                                     for r, b in zip(region, box)))
    try:
        analysis_start = time.monotonic()
        grains = analyze_labels(
            image, args.voxel_size, units=args.units, output_units=args.output_units,
            axes=args.axes, cavities=args.cavities, convex_hull=args.convex_hull,
            classification=args.classification,
            label_ids=None if args.labels is None else [int(v) for v in args.labels.split(",")],
            min_voxels=args.min_voxels, exclude_border=args.exclude_border,
            stl_dir=out if args.export_stl else None, prefix=args.prefix,
            source_name=args.path.name, progress=report,
            workers=args.workers or default_workers(), meshing=args.meshing,
            blur_sigma=args.blur_sigma, scan=scan_reader, smoothing=args.smoothing)
    except (ValueError, ImportError) as exc:
        parser.error(str(exc))
    analysed = [g for g in grains if g.ok]
    choice = args.csv or ("both" if args.summary else "summary")
    if choice != "summary":
        for grain in analysed:
            (out / f"{args.prefix}{grain.label:0{width}d}.csv").write_text(
                grain.result.to_csv(keys), encoding="utf-8", newline="")
    if choice != "particles" and analysed:
        (out / "pyshape_summary.csv").write_text(
            summary_csv_text([g.result for g in analysed], keys,
                             [f"{args.prefix}{g.label:0{width}d}" for g in analysed]),
            encoding="utf-8", newline="")
    if args.export_stl:
        settings = {k: getattr(args, k) for k in ("axes", "cavities", "convex_hull", "min_voxels",
                                                    "exclude_border", "output_units", "crop",
                                                    "meshing", "blur_sigma", "smoothing")}
        if segmentation_settings is not None:
            settings["segmentation"] = segmentation_settings
        (out / "pyshape_voxel_report.json").write_text(json.dumps(
            grain_report(grains, source=str(args.path.name), voxel_size=args.voxel_size,
                         units=args.units, settings=settings,
                         meshing=meshing_description(args.meshing, args.blur_sigma)),
            indent=2, default=str),
            encoding="utf-8")
    failed = [g for g in grains if g.error]
    skipped = [g for g in grains if g.skipped]
    _write_settings(out / "pyshape_settings.txt", args, source, image, segmentation_settings,
                    grains, choice, time.monotonic() - analysis_start)
    print(f"Done: {len(analysed)} grains analysed, {len(skipped)} skipped, {len(failed)} failed. "
          f"Results in {out}")
    if temporary:  # close the memory maps, then delete the files
        import gc

        del image, label_array
        gc.collect()
        for path in temporary:
            try:
                path.unlink()
            except OSError:
                pass
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
