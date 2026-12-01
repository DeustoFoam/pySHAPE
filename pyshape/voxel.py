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
other particle. The command line (``pyshape-voxel``) and the Scan page of the
browser interface use these functions.

Axes and units. The array is indexed ``(z, y, x)``: slice, row, column. The
voxel size is given as ``(dx, dy, dz)`` (or one number for cubic voxels) in
the input ``units``, and mesh coordinates are ``x = column * dx``,
``y = row * dy``, ``z = slice * dz``. Every descriptor is invariant to the
reflection this may imply with respect to how the image is displayed.

Resolution. A mesh of the voxel mask is terraced: its surface area is too
large by a factor that does not vanish as the resolution increases (for a
sphere, several per cent with marching cubes), which lowers the Wadell
sphericity and distorts the surface orientation tensor. Volume, inertia and
the principal dimensions converge. Each grain reports its size in voxels
(``voxels_across``: diameter of the sphere of equal voxel volume) and gets a
warning below :data:`MIN_VOXELS_ACROSS`. The mesh is not smoothed, so that the
results describe the labelled grain exactly (the smoothing option of the
segmentation acts on the grey values, before the grains are labelled).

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

#: Provisional threshold (equivalent diameter, in voxels) below which a grain
#: gets a resolution warning; to be set by the validation study of issue #1.
MIN_VOXELS_ACROSS = 10.0
#: Value of ``AnalysisResult.reader`` for grains meshed from a labelled image.
READER_LABELS = "labels-marching-cubes"
MESHING_DESCRIPTION = "marching cubes (Lewiner) of the label mask at level 0.5, no smoothing"
LABEL_EXTENSIONS = (".tif", ".tiff", ".npy")
_INSTALL = "install the voxel extra: pip install 'pyshape[voxel]'"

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

    ``labels`` is an integer array indexed ``(z, y, x)``; ``voxel_size`` is
    ``(dx, dy, dz)`` in the input units, or None when it was not given.
    ``source_format`` is ``"npy"``, ``"tiff"`` (one file, one or more pages)
    or ``"tiff-slices"`` (a folder with one file per slice). ``notes`` lists
    what the files say about the voxel size, for information only: it is never
    taken from the files, because scanners and reconstruction programs can
    disagree.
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

    ``voxel_size`` (one number, or ``(dx, dy, dz)``) is stored with the image;
    it is never read from the files, whose metadata are reported in ``notes``.
    ``crop`` is an optional ``(z, y, x)`` tuple of slices; only those slices
    are read. A greyscale scan given by mistake is rejected.
    """
    source = VolumeSource(path)
    labels = _as_labels(source.read(crop), source.path.name)
    _check_not_greyscale(labels, source.path.name)
    return LabelImage(labels, _voxel_size(voxel_size), source.path, source.format,
                      len(source.files), source.notes)


def load_scan(path: str | Path, *, crop: Optional[Crop] = None) -> np.ndarray:
    """Read a greyscale scan (or a crop of it) in the same formats as :func:`load_labels`."""
    return VolumeSource(path).read(crop)


@dataclass
class GrainResult:
    """One label of a labelled image.

    ``result`` is the analysis of its mesh, or None when the grain was skipped
    (``skipped`` gives the reason) or failed (``error``). ``voxels_across`` is
    the diameter of the sphere with the grain's voxel volume, in voxels.
    ``n_parts`` counts its separate (face-connected) parts: more than one
    usually means a segmentation problem. ``nodes``/``faces`` hold the mesh
    only with ``keep_meshes=True``.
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


def mesh_label(mask: np.ndarray, voxel_size: VoxelSize, origin: Sequence[int] = (0, 0, 0),
               ) -> tuple[np.ndarray, np.ndarray]:
    """Closed, outward-oriented triangle mesh of a boolean mask indexed (z, y, x).

    ``origin`` is the (z, y, x) index of ``mask[0, 0, 0]`` in the full image;
    vertices are returned as (x, y, z) coordinates scaled by ``voxel_size``
    (dx, dy, dz). The mask is padded by one voxel, so the surface is closed
    also where the grain touches the edge of the crop.
    """
    measure = _require("skimage.measure")
    dx, dy, dz = _voxel_size(voxel_size)
    padded = np.pad(np.asarray(mask, dtype=np.float32), 1)
    verts, faces, _, _ = measure.marching_cubes(
        padded, level=0.5, spacing=(dz, dy, dx), allow_degenerate=False, method="lewiner")
    verts = verts + (np.asarray(origin, dtype=float) - 1) * (dz, dy, dx)
    nodes = verts[:, ::-1].copy()  # (z, y, x) -> (x, y, z): an odd permutation
    faces = np.ascontiguousarray(faces[:, ::-1], dtype=np.int64)  # keeps the winding outward
    tri = nodes[faces] - nodes.mean(axis=0)
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()
    if signed < 0:
        faces = faces[:, ::-1].copy()
    return nodes, faces


def export_meshes(labels, voxel_size: VoxelSize, stl_dir: str | Path, *, prefix: str = "grain_",
                  label_classes: Optional[dict[int, str]] = None, min_voxels: int = 1, exclude_border: bool = False,
                  progress: Optional[Callable[[int, int], None]] = None) -> list[dict]:
    """Write the mesh of every grain as ``<prefix><label>.stl``, without analysing it.

    The meshes are those :func:`analyze_labels` would analyse (same names, same
    coordinates), so a segmentation can be checked, or passed to another
    program, before the analysis. ``labels`` is a label array or a
    :class:`pyshape.segment.Segmentation` (which brings its classes). Returns one record per grain: label,
    class, voxel count, border flag and file name (None when skipped).
    """
    ndimage = _require("scipy.ndimage")
    from .io import write_stl

    if hasattr(labels, "label_classes"):  # a Segmentation
        label_classes = labels.label_classes if label_classes is None else label_classes
        labels = labels.labels
    label_classes = label_classes or {}
    array = _as_labels(labels, "labels")
    size = _voxel_size(voxel_size)
    if size is None:
        raise ValueError("voxel_size is required: one number or (dx, dy, dz), in the input units")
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
                nodes, faces = mesh_label(mask, size, [s.start for s in box])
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


def _mesh_and_analyse(mask, size, origin, options, stl_path, label, keep_meshes):
    """Mesh one grain and analyse it (run in a worker process when there are several)."""
    nodes, faces = mesh_label(mask, size, origin)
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
) -> list[GrainResult]:
    """Mesh and analyse every grain (nonzero label) of a labelled image.

    ``voxel_size`` is ``(dx, dy, dz)`` or one number, in ``units`` (taken
    from a :class:`LabelImage` when not given); ``units``, ``output_units``,
    ``axes``, ``cavities`` and ``convex_hull`` are as in
    :func:`pyshape.analyze_mesh` and apply to every grain. ``label_ids``
    restricts the analysis to some labels. Grains with fewer than
    ``min_voxels`` voxels, and with ``exclude_border`` those touching the
    image border (which may be truncated), are skipped; otherwise a border
    grain gets a warning. ``stl_dir`` writes each grain's mesh as
    ``<prefix><label>.stl`` there. Errors of one grain are recorded, not
    raised. ``progress(done, total, grain)`` is called after each grain.
    ``workers`` > 1 meshes and analyses the grains in that many processes
    (the results and their order are the same); see :func:`default_workers`.

    ``labels`` may also be a :class:`pyshape.segment.Segmentation`; its
    ``label_classes`` (label -> class name) and ``ignored`` (voxels of ignore
    classes) are then used, as when given explicitly: each grain records its
    class, and a grain next to ignored voxels gets a warning, because it may
    be cut by what was ignored.
    """
    ndimage = _require("scipy.ndimage")
    skimage = _require("skimage")
    if hasattr(labels, "label_classes") and hasattr(labels, "ignored"):  # a Segmentation
        label_classes = labels.label_classes if label_classes is None else label_classes
        ignored = labels.ignored if ignored is None else ignored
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
    details_common = {
        "voxel_size": " ".join(f"{v:.9g}" for v in size),
        "meshing": MESHING_DESCRIPTION,
    }
    options = dict(units=units, axes=axes, output_units=output_units, cavities=cavities,
                   convex_hull=convex_hull, classification=classification)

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
                task = (mask, size, [s.start for s in box], options, stl_path, label, keep_meshes)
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
        if grain.voxels_across < MIN_VOXELS_ACROSS:
            result.warnings.append(
                f"only {grain.voxels_across:.1f} voxels across (equivalent diameter): the voxel "
                "surface makes area-based results (surface area, Wadell sphericity, "
                "orientation tensor) unreliable")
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
                 units: str, settings: dict) -> dict[str, object]:
    """JSON-compatible report of a labelled-image analysis (written with the STL files)."""
    from . import __version__

    skimage = _require("skimage")
    return {
        "pyshape_version": __version__,
        "scikit_image_version": skimage.__version__,
        "input": source,
        "voxel_size": list(_voxel_size(voxel_size)),
        "units": units,
        "meshing": MESHING_DESCRIPTION,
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
                            keys=None if args.keys is None else args.keys.split(",")),
        "meshing": MESHING_DESCRIPTION, "min. grain voxels": args.min_voxels,
        "grains touching the border left out": args.exclude_border,
        "processes": default_workers() if args.workers == "auto" else args.workers}
    sections["Result"] = {
        "grains analysed": sum(1 for g in grains if g.ok),
        "grains skipped": sum(1 for g in grains if g.skipped),
        "grains failed": sum(1 for g in grains if g.error),
        "analysis seconds": round(seconds, 1), "CSV files": choice,
        "STL files": args.export_stl, "labels saved": args.save_labels}
    path.write_text(settings_text("pyshape-voxel", sections), encoding="utf-8")


def _workers_arg(value: str) -> int | str:
    """``--workers``: "auto" or a number of processes (at least 1)."""
    import argparse

    if value == "auto":
        return value
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError("a number of processes (1 or more) or auto")
    return number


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
    scan.add_argument("--save-labels", action="store_true",
                      help="also write the labelled image as labels.npy")
    parser.add_argument("--axes", default="pca", choices=list(AXES_METHODS),
                        help="principal dimensions S, I, L (default: pca)")
    parser.add_argument("--cavities", default="fill", choices=list(CAVITY_MODES),
                        help="internal pores of a grain: fill (default) or keep")
    parser.add_argument("--convex-hull", action="store_true",
                        help="analyse the convex hull of each grain instead of the grain")
    parser.add_argument("--labels", help="comma-separated label IDs to analyse (default: all)")
    parser.add_argument("--min-voxels", type=int, default=1,
                        help="skip grains with fewer voxels (default: 1)")
    parser.add_argument("--classification", default="angelidakis",
                        choices=["angelidakis", "zingg"], help="form classes of the Zingg diagram in the CSV files: angelidakis (Angelidakis et al. 2022; default) or zingg (Zingg 1935, 2/3 limits)")
    parser.add_argument("--workers", type=_workers_arg, default="auto",
                        help="processes for the segmentation and the analysis of the grains: a "
                             "number, or auto (default): the segmentation's number is estimated "
                             "from the memory, the grain size and the speed measured on a sample "
                             "block; the analysis uses all cores but one")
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

            def stage(name, done, total):
                if total > 1:
                    print(f"  {name}: {done} of {total}", flush=True)

            image = segment_source(source, classes, crop=crop, voxel_size=args.voxel_size,
                                   smooth_sigma=args.smooth, min_region=args.min_region,
                                   split=args.split, h=args.h, min_voxels=args.min_voxels,
                                   memory=None if args.memory is None else args.memory * 1024 ** 3,
                                   allocate=allocate, progress=stage, workers=args.workers,
                                   on_plan=lambda info: print(f"  plan: {info['text']}", flush=True))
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
            workers=default_workers() if args.workers == "auto" else args.workers)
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
                                                    "exclude_border", "output_units", "crop")}
        if segmentation_settings is not None:
            settings["segmentation"] = segmentation_settings
        (out / "pyshape_voxel_report.json").write_text(json.dumps(
            grain_report(grains, source=str(args.path.name), voxel_size=args.voxel_size,
                         units=args.units, settings=settings), indent=2, default=str),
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
