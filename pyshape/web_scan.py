"""HTTP API of the Scan page: µCT scans and labelled images in the browser (#1).

A scan is too large for one upload, so the browser creates a **job** and sends
the slices one request at a time (each under the upload limit of the other
pages) into a temporary folder of the job. The server then reads only what
each step needs: a section for the preview, a sample for the histogram, the
chosen region for the segmentation. Vertical (Y and X) sections would need
every slice, so a reduced copy of the volume (at most :data:`PREVIEW_SIZE`
voxels per side) is read once in the background when the scan is opened, and
those sections come from it.

The job folder is deleted when the browser deletes the job, when the job has
been idle for :data:`JOB_IDLE_SECONDS`, and when the server stops. A server
that was killed cannot clean up, so each server holds a lock in its folder,
and folders whose lock nobody holds are removed when a server opens its
first job. The server never reads a path given in a request: files are stored
under numbered names.
"""
from __future__ import annotations

import importlib
import itertools
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from .analysis import OUTPUT_UNITS, UNIT_SCALES
from .voxel import (  # noqa: F401 (MESHING_DESCRIPTION: kept importable from here)
    BLUR_SIGMA, MESHING_DESCRIPTION, MESHING_METHODS, meshing_description,
)
from .bounding import AXES_METHODS
from .form import FORM_CLASSIFICATIONS
from .preprocess import CAVITY_MODES

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_JOB_BYTES = 64 * 1024 ** 3
MAX_JOBS = 4
JOB_IDLE_SECONDS = 3 * 3600
SCAN_EXTENSIONS = (".tif", ".tiff", ".npy")
PREVIEW_SIZE = 512             # voxels per side of the reduced copy for vertical sections
PREVIEW_MAX_BYTES = 512 * 1024 ** 2
HISTOGRAM_BINS = 512           # at most, over the whole grey range of the sample
ROOT_PREFIX = "pyshape-scan-"
WORK_DIR_VARIABLE = "PYSHAPE_WORK_DIR"
DEFAULT_WORK_DIR = ".pyshape-temp"
ANALYSIS_WORKERS = None        # processes for the analysis of grains (None: all cores but one)
LOCK_NAME = "server.lock"
_JOB_ID = re.compile(r"^[0-9a-f]{32}$")
STL_FOLDER = "stl"
_STL_NAME = re.compile(r"^grain_[0-9]+\.stl$")


@dataclass
class ScanJob:
    """Server-side state of one scan analysed in the browser."""

    id: str
    folder: Path
    touched: float = field(default_factory=time.monotonic)
    files: dict[int, Path] = field(default_factory=dict)
    size: int = 0
    source: object = None          # pyshape.voxel.VolumeSource once opened
    kind: str = ""                 # "scan" or "labels"
    labels: Optional[np.ndarray] = None
    label_classes: Optional[dict[int, str]] = None
    ignored: Optional[np.ndarray] = None
    crop: Optional[tuple[slice, slice, slice]] = None
    segmentation: Optional[dict] = None
    segment_counts: Optional[dict] = None
    progress: dict = field(default_factory=lambda: {"stage": "", "done": 0, "total": 0})
    lock: threading.Lock = field(default_factory=threading.Lock)
    preview: Optional[np.ndarray] = None   # reduced copy for vertical sections
    preview_step: int = 1
    preview_state: dict = field(default_factory=lambda: {"done": 0, "total": 0, "error": None})
    closed: bool = False
    stop: threading.Event = field(default_factory=threading.Event)
    runs: int = 0                  # segmentations so far: names the label files on disk


def _try_lock(handle) -> bool:
    """Non-blocking exclusive lock on the first byte of an open file."""
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def remove_stale_roots(base: Optional[Path] = None, *, keep: Optional[Path] = None) -> list[Path]:
    """Remove job folders left by servers that were killed (their lock is free).

    Folders without a lock file (older versions) are removed after an hour.
    Returns the folders removed.
    """
    base = Path(base or tempfile.gettempdir())
    removed = []
    for folder in base.glob(f"{ROOT_PREFIX}*"):
        if not folder.is_dir() or folder == keep:
            continue
        lock = folder / LOCK_NAME
        if lock.exists():
            try:
                with lock.open("r+b") as handle:
                    if not _try_lock(handle):
                        continue  # a running server owns it
            except OSError:
                continue
        elif time.time() - folder.stat().st_mtime < 3600:
            continue
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            removed.append(folder)
    return removed


class ScanJobs:
    """The jobs of one server, in a private temporary folder created with the first job."""

    def __init__(self, base: Optional[str | Path] = None):
        # Where the job folders go: the folder given (``pyshape-web --work-dir``, or the
        # PYSHAPE_WORK_DIR variable), else .pyshape-temp in the folder the server was started
        # from, not the system's temporary folder (often a small or synced profile drive).
        base = base or os.environ.get(WORK_DIR_VARIABLE) or Path.cwd() / DEFAULT_WORK_DIR
        self.base = Path(base)
        self.root: Optional[Path] = None
        self._lock_handle = None
        self.jobs: dict[str, ScanJob] = {}
        self.guard = threading.Lock()

    def _ensure_root(self) -> Path:
        if self.root is None:
            self.base.mkdir(parents=True, exist_ok=True)
            remove_stale_roots(self.base)
            self.root = Path(tempfile.mkdtemp(prefix=ROOT_PREFIX, dir=self.base))
            self._lock_handle = (self.root / LOCK_NAME).open("w+b")
            self._lock_handle.write(b"\0")
            self._lock_handle.flush()
            _try_lock(self._lock_handle)
        return self.root

    def expire(self) -> None:
        now = time.monotonic()
        with self.guard:
            for job_id in [j for j, job in self.jobs.items()
                           if now - job.touched > JOB_IDLE_SECONDS and not job.lock.locked()]:
                self._drop(job_id)

    def _drop(self, job_id: str) -> None:
        job = self.jobs.pop(job_id, None)
        if job is not None:
            job.closed = True
            job.stop.set()
            job.preview = None
            _release_labels(job)
            shutil.rmtree(job.folder, ignore_errors=True)

    def create(self) -> ScanJob:
        self.expire()
        with self.guard:
            if len(self.jobs) >= MAX_JOBS:
                # A closed or crashed page cannot always delete its job: make room by
                # dropping the job idle for longest, unless every job is working.
                idle = [job for job in self.jobs.values() if not job.lock.locked()]
                if not idle:
                    raise HTTPException(429, f"{MAX_JOBS} scans are being processed; wait until "
                                             "one has finished.")
                self._drop(min(idle, key=lambda job: job.touched).id)
            job_id = uuid.uuid4().hex
            folder = self._ensure_root() / job_id
            folder.mkdir()
            job = ScanJob(job_id, folder)
            self.jobs[job_id] = job
            return job

    def get(self, job_id: str) -> ScanJob:
        if not _JOB_ID.match(job_id):
            raise HTTPException(404, "Unknown scan job.")
        job = self.jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown or expired scan job; choose the scan again.")
        job.touched = time.monotonic()
        return job

    def delete(self, job_id: str) -> None:
        self.get(job_id)
        with self.guard:
            self._drop(job_id)

    def close(self) -> None:
        with self.guard:
            for job_id in list(self.jobs):
                self._drop(job_id)
            if self._lock_handle is not None:
                self._lock_handle.close()
                self._lock_handle = None
            if self.root is not None:
                shutil.rmtree(self.root, ignore_errors=True)
                self.root = None


# --- request and response models -------------------------------------------------

class JobCreated(BaseModel):
    job_id: str = Field(description="Identifier of the job, used in every other request.")


class Upload(BaseModel):
    files: int = Field(description="Files received so far.")
    bytes: int = Field(description="Bytes received so far.")


class Histogram(BaseModel):
    edges: list[float] = Field(description="Bin edges (one more than `counts`), from the lowest "
                                           "to the highest grey value of the sample.")
    counts: list[int] = Field(description="Voxels per bin, from a sample of up to 16 slices.")
    integer: bool = Field(False, description="True when the grey values are whole numbers (an "
                                             "8- or 16-bit scan): the edges are integers and bin "
                                             "k holds the values edges[k] ... edges[k+1] - 1.")


class ScanInfo(BaseModel):
    shape: list[int] = Field(description="Volume size (z, y, x) in voxels.")
    dtype: str = Field(description="Data type of the voxels.")
    format: str = Field(description="`tiff-slices`, `tiff` or `npy`.")
    files: int = Field(description="Number of files.")
    kind: str = Field(description="`labels` when the image looks labelled (one integer per "
                                  "grain), otherwise `scan` (greyscale).")
    notes: list[str] = Field(description="What the files say about the voxel size, for "
                                         "information only: it is never applied.")
    window: list[float] = Field(description="Suggested display range (0.5 and 99.5 percentiles).")
    suggested_threshold: Optional[float] = Field(description="Otsu threshold of the sample, a "
                                                             "starting point for a particle class.")
    histogram: Histogram


class GreyClassModel(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    low: float
    high: float
    role: Literal["particle", "ignore"] = "particle"


class CropModel(BaseModel):
    z: Optional[list[int]] = Field(None, description="[first, last + 1] slice; null: all.")
    y: Optional[list[int]] = None
    x: Optional[list[int]] = None


class SegmentRequest(BaseModel):
    classes: list[GreyClassModel] = Field(default_factory=list, description="Grey-level "
                                          "classes; empty for a labelled image.")
    crop: CropModel = Field(default_factory=CropModel)
    voxel_size: list[float] = Field(description="(dx, dy, dz): XY pixel size and Z spacing.")
    smooth_sigma: float = Field(1.0, ge=0, le=5)
    min_region: int = Field(64, ge=0)
    split: Literal["none", "watershed"] = "watershed"
    h: float = Field(4.0, gt=0)
    min_voxels: int = Field(1, ge=1)
    refine_levels: bool = True
    memory_gb: Optional[float] = Field(None, gt=0, description="Memory budget of the "
                                       "segmentation; a larger region is processed in blocks. "
                                       "Default: half of the memory available.")
    workers: int = Field(1, ge=1, description="Processes that segment blocks at once (default "
                         "1). Each holds one block, so the memory budget is shared: more "
                         "processes mean smaller blocks and more work in their margins.")


class SegmentResponse(BaseModel):
    grains: int = Field(description="Number of grains (labels).")
    counts: dict[str, int] = Field(description="Grains per class and those dropped.")
    crop: list[list[int]] = Field(description="Region used, [[z0, z1], [y0, y1], [x0, x1]].")
    settings: dict[str, object]
    seconds: float


class AnalyzeRequest(BaseModel):
    voxel_size: list[float] = Field(description="(dx, dy, dz) in `units`.")
    units: str = Field("as-is", json_schema_extra={"enum": list(UNIT_SCALES)})
    output_units: str = Field("m", json_schema_extra={"enum": ["same", *OUTPUT_UNITS]})
    axes: str = Field("pca", json_schema_extra={"enum": list(AXES_METHODS)})
    cavities: str = Field("fill", json_schema_extra={"enum": list(CAVITY_MODES)})
    convex_hull: bool = False
    classification: Literal[tuple(FORM_CLASSIFICATIONS)] = Field(  # type: ignore[valid-type]
        "angelidakis", description="Form classes of the Zingg diagram: Angelidakis et al. "
        "(2022) or Zingg (1935).")
    exclude_border: bool = False
    min_voxels: int = Field(1, ge=1)
    keys: Optional[list[str]] = None
    source: str = Field("", max_length=500, description="How the page describes the scan "
                        "(folder and file names), for the settings file.")
    meshing: Literal[MESHING_METHODS] = Field(  # type: ignore[valid-type]
        "mask", description="How grains are meshed: `mask` (marching cubes of the label mask), "
        "`blur` (of the mask blurred by `blur_sigma` voxels) or `grey` (of the grey values at "
        "each grain's surface level; needs a greyscale scan segmented by this job).")
    blur_sigma: float = Field(BLUR_SIGMA, gt=0, le=5, description="Gaussian sigma in voxels "
                              "for `meshing` = `blur`.")
    smoothing: int = Field(0, ge=0, le=1000, description="Taubin smoothing passes applied to "
                           "each grain's mesh before the analysis; STL files are not smoothed.")
    stl: bool = Field(False, description="Keep each analysed grain's mesh as an STL file "
                                         "(in the voxel-size units), fetched with `/stl/{name}`.")


class MeshRequest(BaseModel):
    voxel_size: list[float] = Field(description="(dx, dy, dz), the unit of the STL files.")
    units: str = Field("as-is", json_schema_extra={"enum": list(UNIT_SCALES)})
    min_voxels: int = Field(1, ge=1)
    exclude_border: bool = False
    source: str = Field("", max_length=500, description="How the page describes the scan "
                        "(folder and file names), for the settings file.")
    meshing: Literal[MESHING_METHODS] = Field(  # type: ignore[valid-type]
        "mask", description="How grains are meshed, as for the analysis: `mask`, `blur` or "
        "`grey`.")
    blur_sigma: float = Field(BLUR_SIGMA, gt=0, le=5, description="Gaussian sigma in voxels "
                              "for `meshing` = `blur`.")


class Progress(BaseModel):
    stage: str
    done: int
    total: int
    detail: str = Field("", description="The segmentation's plan in words (processes, "
                        "blocks, extra work in the margins, and a warning when the blocks are "
                        "mostly margin), once it is known.")


def _grey_reader(job: ScanJob, meshing: str):
    """For ``meshing="grey"``, a function returning the grey values of a box of the labels."""
    if meshing != "grey":
        return None
    if job.label_classes is None:
        raise HTTPException(422, "Meshing by grey values needs a greyscale scan "
                                 "segmented on this page, not a labelled image.")
    region = job.crop

    def read(box):
        return job.source.read(tuple(slice(r.start + b.start, r.start + b.stop)
                                     for r, b in zip(region, box)))
    return read


def _source_from_files(job: ScanJob):
    from .voxel import VolumeSource

    files = [job.files[i] for i in sorted(job.files)]
    if not files:
        raise HTTPException(422, "No files were uploaded.")
    if len(files) == 1:
        return VolumeSource(files[0])
    if any(f.suffix == ".npy" for f in files):
        raise HTTPException(422, "Send one .npy file, or a folder of TIFF slices.")
    return VolumeSource(job.folder)


def _crop(request: CropModel, shape) -> tuple[slice, slice, slice]:
    out = []
    for name, n in zip("zyx", shape):
        bounds = getattr(request, name)
        start, stop = (0, n) if not bounds else (max(0, int(bounds[0])), min(n, int(bounds[1])))
        if stop <= start:
            raise HTTPException(422, f"Empty region along {name}.")
        out.append(slice(start, stop))
    return tuple(out)


def _left_out(request) -> str:
    parts = [f"fewer than {request.min_voxels} voxels"]
    if request.exclude_border:
        parts.append("touching the region border")
    return ", ".join(parts)


def _settings_text(job: ScanJob, voxel_size, units: str, source: str,
                   sections: dict[str, dict]) -> str:
    """Readable record of how the grains were made (pyshape_settings.txt)."""
    from datetime import datetime

    from . import __version__

    def value(v):
        if isinstance(v, float):
            return f"{v:.6g}"
        if isinstance(v, bool):
            return "yes" if v else "no"
        return "-" if v is None else str(v)

    settings = dict(job.segmentation or {})
    lines = [f"pySHAPE {__version__}, Scan page, {datetime.now().isoformat(timespec='seconds')}",
             ""]
    scan = {"source": source or "-",
            "files": f"{len(job.source.files)} ({job.source.format})",
            "shape (z, y, x)": " x ".join(map(str, job.source.shape)),
            "data type": job.source.dtype,
            "kind": "labelled image" if job.kind == "labels" else "greyscale scan",
            "region": " ".join(f"{a} {s.start}:{s.stop}" for a, s in zip("zyx", job.crop)),
            "voxel size (dx, dy, dz)": " ".join(value(float(v)) for v in voxel_size) + f" {units}"}
    blocks = {"Scan": scan}
    if settings.pop("labelled_image", False):
        blocks["Segmentation"] = {"labels": "read from the labelled image"}
    elif settings:
        classes = settings.pop("classes", [])
        segmentation = {}
        for c in classes:
            high = "max" if c["high"] == float("inf") or c["high"] >= 1e300 else value(c["high"])
            segmentation[f"class {c['name']}"] = f"{value(c['low'])} ... {high} ({c['role']})"
        for key, label in (("threshold", "particle threshold (lowest particle bound)"),
                           ("smooth_sigma", "smoothing sigma (voxels)"),
                           ("min_region", "noise: min. region (voxels)"),
                           ("split", "touching grains"), ("h", "watershed h (voxels)"),
                           ("marker_step", "watershed marker step"),
                           ("min_voxels", "min. grain voxels"), ("class_from", "class from"),
                           ("refine_levels", "surface level per grain"),
                           ("background", "background grey value")):
            if key in settings:
                segmentation[label] = settings.pop(key)
        segmentation.update(settings)
        blocks["Segmentation"] = segmentation
    if job.segment_counts:
        blocks["Segmentation result"] = {k.replace("_", " "): v
                                         for k, v in job.segment_counts.items()}
    blocks.update(sections)
    for title, entries in blocks.items():
        lines.append(title)
        lines.extend(f"  {key}: {value(v)}" for key, v in entries.items())
        lines.append("")
    return "\n".join(lines)


def _release_labels(job: ScanJob) -> None:
    """Close the label files of the last segmentation (memory maps) and delete them."""
    import gc

    old = [getattr(a, "filename", None) for a in (job.labels, job.ignored)]
    job.labels = job.ignored = None
    gc.collect()  # a memory-mapped file cannot be deleted on Windows while it is open
    for name in old:
        if name:
            Path(name).unlink(missing_ok=True)


LABEL_SLAB_VOXELS = 32 * 1024 ** 2   # voxels of a labelled image read at a time


def _labels_to_disk(source, crop, allocate, report, stop):
    """Copy the labels of a region to a uint32 file, a slab of slices at a time, so that a
    labelled image of any size needs little memory. Returns the labels and the counts."""
    from .segment import SegmentationCancelled
    from .voxel import _as_labels

    zs, ys, xs = crop
    shape = (zs.stop - zs.start, ys.stop - ys.start, xs.stop - xs.start)
    labels = allocate("labels", shape, np.dtype(np.uint32))
    step = max(1, LABEL_SLAB_VOXELS // (shape[1] * shape[2]))
    present: set[int] = set()
    for z0 in range(0, shape[0], step):
        if stop():
            raise SegmentationCancelled("stopped")
        z1 = min(shape[0], z0 + step)
        part = _as_labels(source.read((slice(zs.start + z0, zs.start + z1), ys, xs)), "labels")
        if part.size and int(part.max()) >= 2 ** 32:
            raise ValueError("labels: values of 2^32 and above are not supported")
        labels[z0:z1] = part
        present.update(np.unique(part).tolist())
        report("reading the labels", z1, shape[0])
    present.discard(0)
    return labels, {"labels": len(present)}


def _step(shape2d, max_size: int) -> int:
    return max(1, math.ceil(max(shape2d) / max_size))


def _binary(array: np.ndarray, dtype: str, step: int, index: int) -> Response:
    array = np.ascontiguousarray(array, dtype=dtype)
    return Response(array.tobytes(), media_type="application/octet-stream", headers={
        "X-Height": str(array.shape[0]), "X-Width": str(array.shape[1]), "X-Step": str(step),
        "X-Index": str(index), "Cache-Control": "no-store"})


def _preview_step(shape, itemsize: int) -> int:
    step = max(1, math.ceil(max(shape) / PREVIEW_SIZE))
    while math.prod(math.ceil(n / step) for n in shape) * itemsize > PREVIEW_MAX_BYTES:
        step += 1
    return step


def _build_preview(job: ScanJob) -> None:
    """Read every preview_step-th slice once, reduced, for the Y and X sections."""
    source = job.source
    step = job.preview_step
    nz, ny, nx = source.shape
    try:
        preview = np.empty((math.ceil(nz / step), math.ceil(ny / step), math.ceil(nx / step)),
                           dtype=source.dtype)
        for i, z in enumerate(range(0, nz, step)):
            if job.closed:
                return
            preview[i] = source._slice(z)[::step, ::step]
            job.preview_state["done"] = i + 1
        job.preview = preview
    except Exception as exc:  # reported to the page by the section request
        job.preview_state["error"] = f"{type(exc).__name__}: {exc}"


def _section_shape(shape, axis: str):
    nz, ny, nx = shape
    return {"z": (ny, nx), "y": (nz, nx), "x": (nz, ny)}[axis]


def _bin_widths():
    """Whole-number bin widths 1, 2, 4, 5, 10, 20, 25, 40, 50, 100, ... (at most twice apart)."""
    for power in itertools.count():
        for mantissa in (1, 2, 2.5, 4, 5):
            width = mantissa * 10 ** power
            if width == int(width):
                yield int(width)


def _grey_histogram(values: np.ndarray, integer: bool) -> dict:
    """Histogram of the sample over its whole range, from its lowest to its highest value.

    Whole grey values (``integer``) get integer edges and the same number of values in
    every bin: one value per bin when the range fits in :data:`HISTOGRAM_BINS` bins (an
    8-bit scan), otherwise a round number of values (a 16-bit scan), so that no bin gets
    more grey values than its neighbours.
    """
    low, high = float(values.min()), float(values.max())
    if integer:
        width = next(w for w in _bin_widths() if high // w - low // w + 1 <= HISTOGRAM_BINS)
        start = low // width * width
        n = int(high // width - low // width) + 1
        counts = np.bincount(((values - start) // width).astype(np.int64), minlength=n)
        edges = start + width * np.arange(n + 1)
    else:
        counts, edges = np.histogram(values, bins=HISTOGRAM_BINS,
                                     range=(low, high if high > low else low + 1))
    return {"edges": edges.tolist(), "counts": counts.tolist(), "integer": integer}


#: Modules the Scan page needs (the ``voxel`` extra) and the packages that install them.
SCAN_PACKAGES = {"skimage": "scikit-image", "tifffile": "tifffile", "scipy": "scipy"}


def missing_scan_packages() -> list[str]:
    """The packages of ``SCAN_PACKAGES`` that cannot be imported, by package name."""
    missing = []
    for module, package in SCAN_PACKAGES.items():
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(package)
    return missing


def make_router(jobs: ScanJobs) -> APIRouter:
    router = APIRouter(prefix="/api/scan", tags=["scan"])

    def require_extra():
        missing = missing_scan_packages()
        if missing:
            names = ", ".join(missing)
            raise HTTPException(
                503, f"Scans need {names} on the server, and the Python that runs it "
                f"({sys.executable}) does not have {'it' if len(missing) == 1 else 'them'}. "
                f"Install with: \"{sys.executable}\" -m pip install {' '.join(missing)} "
                "(or pip install \"pyshape-particles[voxel]\"), then restart pyshape-web.")

    @router.post("/jobs", summary="Start a scan job", response_model=JobCreated)
    def create_job() -> dict:
        """Creates an empty job; upload the files next, then open it."""
        require_extra()
        return {"job_id": jobs.create().id}

    @router.post("/jobs/{job_id}/files", summary="Upload one file of the scan",
                 response_model=Upload)
    def upload(job_id: str, index: int = Form(..., ge=0, le=1_000_000,
                                             description="Position of the slice (0 for the first)."),
               file: UploadFile = File(..., description="A TIFF slice, or one TIFF or .npy "
                                                        "file with the whole volume.")) -> dict:
        """Stores one file (up to 32 MiB) under a numbered name. Slices must be sent with
        their position, in the natural order of their names."""
        job = jobs.get(job_id)
        extension = Path((file.filename or "").replace("\\", "/")).suffix.lower()
        if extension not in SCAN_EXTENSIONS:
            raise HTTPException(415, f"Unsupported file type '{extension}'. Accepted: "
                                     f"{', '.join(SCAN_EXTENSIONS)}.")
        if job.source is not None:
            raise HTTPException(409, "The scan is already open; start a new job to add files.")
        target = job.folder / f"{index:07d}{extension}"
        size = 0
        with target.open("wb") as stream:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE_BYTES or job.size + size > MAX_JOB_BYTES:
                    stream.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, "File or scan too large (32 MiB per file, "
                                             f"{MAX_JOB_BYTES // 1024 ** 3} GiB per scan).")
                stream.write(chunk)
        with job.lock:
            old = job.files.get(index)
            if old is not None and old != target:
                old.unlink(missing_ok=True)
            job.files[index] = target
            job.size += size
        return {"files": len(job.files), "bytes": job.size}

    @router.post("/jobs/{job_id}/open", summary="Open the uploaded scan", response_model=ScanInfo)
    def open_job(job_id: str) -> dict:
        """Reads the shape, a sample for the histogram and the notes of the files, and
        guesses whether the image is labelled or greyscale."""
        from .voxel import _check_not_greyscale

        job = jobs.get(job_id)
        with job.lock:
            try:
                job.source = _source_from_files(job)
                sample = job.source.sample()
            except (ValueError, OSError) as exc:
                job.source = None
                raise HTTPException(422, str(exc)) from exc
        source = job.source
        values = sample.astype(np.float64)
        values = values[np.isfinite(values)]  # NaN outside the field of view of some programs
        if not values.size:
            values = np.zeros(1)
        integer = bool(np.issubdtype(source.dtype, np.integer) or source.dtype == bool
                       or np.all(values == np.floor(values)))
        kind = "scan"
        if np.issubdtype(source.dtype, np.integer) or source.dtype == bool:
            try:
                probe = source.read((slice(source.shape[0] // 2, source.shape[0] // 2 + 1),
                                     None, None))
                _check_not_greyscale(np.repeat(probe, 2, axis=0), "probe")
                kind = "labels" if probe.max() < 2 ** 31 else "scan"
            except ValueError:
                kind = "scan"
        job.kind = kind
        job.preview = None
        job.preview_step = _preview_step(source.shape, np.dtype(source.dtype).itemsize)
        job.preview_state = {"done": 0, "total": math.ceil(source.shape[0] / job.preview_step),
                             "error": None}
        threading.Thread(target=_build_preview, args=(job,), daemon=True).start()
        low, high = np.percentile(values, [0.1, 99.9])  # range of the Otsu threshold
        if high <= low:
            high = low + 1
        threshold = None
        if kind == "scan":
            from skimage.filters import threshold_otsu

            threshold = float(threshold_otsu(values[(values >= low) & (values <= high)]))
        window = [float(v) for v in np.percentile(values, [0.5, 99.5])]
        return {"shape": list(source.shape), "dtype": str(source.dtype), "format": source.format,
                "files": len(source.files), "kind": kind, "notes": source.notes,
                "window": window, "suggested_threshold": threshold,
                "histogram": _grey_histogram(values, integer)}

    def opened(job_id: str) -> ScanJob:
        job = jobs.get(job_id)
        if job.source is None:
            raise HTTPException(409, "Open the scan first.")
        return job

    @router.get("/jobs/{job_id}/section", summary="A section of the scan (raw values)",
                response_class=Response)
    def section(job_id: str, axis: Literal["z", "y", "x"] = "z", index: int = Query(0, ge=0),
                max_size: int = Query(800, ge=64, le=4096)) -> Response:
        """Returns the grey values of a section as little-endian float32, every `X-Step`-th
        voxel, with the size in the headers `X-Height` and `X-Width` and the section shown in
        `X-Index`. Y and X sections come from a reduced copy that is read in the background
        after `/open`; until it is ready they answer 202 with the progress."""
        job = opened(job_id)
        if axis == "z":
            step = _step(_section_shape(job.source.shape, axis), max_size)
            index = min(index, job.source.shape[0] - 1)
            return _binary(job.source.section(axis, index, step), "<f4", step, index)
        state = job.preview_state
        if job.preview is None:
            if state["error"]:
                raise HTTPException(500, f"Could not prepare the vertical sections: {state['error']}")
            # 202: not an error (browsers log 4xx as failed requests); the page retries.
            return JSONResponse({"detail": f"Preparing the vertical sections: {state['done']} "
                                           f"of {state['total']} slices read."}, status_code=202)
        step = job.preview_step
        n = job.source.shape["zyx".index(axis)]
        local = min(index, n - 1) // step
        data = job.preview[:, local, :] if axis == "y" else job.preview[:, :, local]
        return _binary(data, "<f4", step, local * step)

    @router.get("/jobs/{job_id}/labels-section", summary="Grain labels of a section",
                response_class=Response)
    def labels_section(job_id: str, axis: Literal["z", "y", "x"] = "z",
                       index: int = Query(0, ge=0), max_size: int = Query(800, ge=64, le=4096),
                       ) -> Response:
        """Labels (little-endian uint32, 0 outside the grains and the region) on the same
        grid as `/section`, after `/segment`."""
        job = opened(job_id)
        if job.labels is None:
            raise HTTPException(409, "Segment the scan first.")
        shape = job.source.shape
        if axis == "z":
            step = _step(_section_shape(shape, axis), max_size)
            index = min(index, shape[0] - 1)
        else:  # the grid of the reduced copy, as /section
            step = job.preview_step
            index = (min(index, shape["zyx".index(axis)] - 1) // step) * step
        full = np.zeros(_section_shape(shape, axis), dtype=np.uint32)
        zs, ys, xs = job.crop
        axis_slice = {"z": zs, "y": ys, "x": xs}[axis]
        if axis_slice.start <= index < axis_slice.stop:
            local = index - axis_slice.start
            if axis == "z":
                full[ys, xs] = job.labels[local]
            elif axis == "y":
                full[zs, xs] = job.labels[:, local, :]
            else:
                full[zs, ys] = job.labels[:, :, local]
        return _binary(full[::step, ::step], "<u4", step, index)

    @router.post("/jobs/{job_id}/segment", summary="Segment the scan (or read the labels)",
                 response_model=SegmentResponse)
    def segment(job_id: str, request: SegmentRequest) -> dict:
        """Reads the chosen region and labels its grains: by the grey-level classes for a
        scan, or as they are for a labelled image (no classes)."""
        from .segment import BYTES_PER_VOXEL_KEPT, SegmentationCancelled, segment_source
        from .voxel import _voxel_size

        job = opened(job_id)
        start = time.monotonic()
        try:
            size = _voxel_size(request.voxel_size)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        crop = _crop(request.crop, job.source.shape)
        voxels = math.prod(s.stop - s.start for s in crop)
        free = shutil.disk_usage(job.folder).free
        if request.classes and voxels * BYTES_PER_VOXEL_KEPT > free - 1024 ** 3:
            raise HTTPException(507, f"Not enough disk space for the labels: "
                                     f"{voxels * BYTES_PER_VOXEL_KEPT / 1e9:.1f} GB needed, "
                                     f"{free / 1e9:.1f} GB free in the temporary folder.")
        with job.lock:
            job.progress = {"stage": "reading", "done": 0, "total": 1}
            job.stop.clear()
            _release_labels(job)
            job.runs += 1

            def allocate(name, shape, dtype):  # labels on disk: no memory held between steps
                return np.lib.format.open_memmap(job.folder / f"{name}_{job.runs}.npy",
                                                 mode="w+", dtype=dtype, shape=shape)

            plan = {"text": ""}

            def report(stage, done, total):
                job.progress = {"stage": stage, "done": done, "total": total,
                                "detail": plan["text"]}

            def planned(info):
                plan["text"] = info["text"] + (f". Warning: {info['warning']}"
                                               if info["warning"] else "")
                job.progress = {**job.progress, "detail": plan["text"]}

            try:
                if request.classes:
                    result = segment_source(
                        job.source, [c.model_dump() for c in request.classes], crop=crop,
                        voxel_size=size, smooth_sigma=request.smooth_sigma,
                        min_region=request.min_region, split=request.split, h=request.h,
                        min_voxels=request.min_voxels, refine_levels=request.refine_levels,
                        memory=None if request.memory_gb is None else request.memory_gb * 1024 ** 3,
                        allocate=allocate, progress=report, cancel=job.stop.is_set,
                        workers=request.workers,
                        on_plan=planned)
                    job.labels, job.label_classes, job.ignored = (
                        result.labels, result.label_classes, result.ignored)
                    counts, settings = result.counts, result.settings
                else:  # a labelled image: copied to disk slab by slab, nothing to compute
                    job.labels, counts = _labels_to_disk(job.source, crop, allocate, report,
                                                         job.stop.is_set)
                    job.label_classes, job.ignored = None, None
                    settings = {"labelled_image": True}
            except SegmentationCancelled as exc:
                _release_labels(job)
                raise HTTPException(409, "Segmentation stopped.") from exc
            except ValueError as exc:
                _release_labels(job)
                raise HTTPException(422, str(exc)) from exc
            finally:
                job.progress = {"stage": "", "done": 0, "total": 0}
            job.crop = crop
            job.segmentation = settings
            job.segment_counts = counts
        grains = len(job.label_classes) if job.label_classes is not None else counts["labels"]
        return {"grains": grains, "counts": counts,
                "crop": [[s.start, s.stop] for s in crop], "settings": settings,
                "seconds": round(time.monotonic() - start, 2)}

    @router.post("/jobs/{job_id}/stop", summary="Stop the running segmentation")
    def stop(job_id: str) -> dict:
        """Asks the segmentation to stop after the block it is working on."""
        jobs.get(job_id).stop.set()
        return {"stopping": True}

    @router.get("/jobs/{job_id}/progress", summary="Progress of the running step",
                response_model=Progress)
    def progress(job_id: str) -> dict:
        return dict(jobs.get(job_id).progress)

    @router.post("/jobs/{job_id}/analyze", summary="Mesh and analyse every grain")
    def analyze(job_id: str, request: AnalyzeRequest) -> dict:
        """Meshes and analyses every grain of the segmented region. Returns, per grain, its
        label, class, size in voxels, flags, the result record and its CSV text, and the
        summary CSV. Poll `/progress` meanwhile."""
        from .batch import summary_csv_text
        from .voxel import analyze_labels, default_workers

        job = opened(job_id)
        if job.labels is None:
            raise HTTPException(409, "Segment the scan first.")
        for name, value, allowed in (("units", request.units, UNIT_SCALES),
                                     ("axes", request.axes, AXES_METHODS),
                                     ("cavities", request.cavities, CAVITY_MODES)):
            if value not in allowed:
                raise HTTPException(422, f"Unknown {name} '{value}'.")
        if request.output_units != "same" and request.output_units not in OUTPUT_UNITS:
            raise HTTPException(422, f"Unknown output units '{request.output_units}'.")
        source_name = "scan region " + " ".join(
            f"{axis}{s.start}:{s.stop}" for axis, s in zip("zyx", job.crop))
        scan_reader = _grey_reader(job, request.meshing)
        def report(done, total, grain):
            job.progress = {"stage": "analysing", "done": done, "total": total}

        stl_dir = job.folder / STL_FOLDER
        with job.lock:
            shutil.rmtree(stl_dir, ignore_errors=True)  # meshes of an earlier analysis
            try:
                grains = analyze_labels(
                    job.labels, request.voxel_size, units=request.units,
                    output_units=request.output_units, axes=request.axes,
                    cavities=request.cavities, convex_hull=request.convex_hull,
                    classification=request.classification,
                    min_voxels=request.min_voxels, exclude_border=request.exclude_border,
                    label_classes=job.label_classes, ignored=job.ignored,
                    source_name=source_name, progress=report,
                    stl_dir=stl_dir if request.stl else None,
                    workers=ANALYSIS_WORKERS or default_workers(), meshing=request.meshing,
                    blur_sigma=request.blur_sigma, scan=scan_reader,
                    grey_settings=job.segmentation if request.meshing == "grey" else None,
                    smoothing=request.smoothing)
            except (ValueError, ImportError) as exc:
                raise HTTPException(422, str(exc)) from exc
            finally:
                job.progress = {"stage": "", "done": 0, "total": 0}
        width = max(4, len(str(max((g.label for g in grains), default=0))))
        out = []
        analysed = [g for g in grains if g.ok]
        for g in grains:
            item = {"label": g.label, "name": f"grain_{g.label:0{width}d}",
                    "class": (job.label_classes or {}).get(g.label, ""),
                    "n_voxels": g.n_voxels, "voxels_across": round(g.voxels_across, 2),
                    "touches_border": g.touches_border, "skipped": g.skipped, "error": g.error,
                    "result": None, "csv": None,
                    "stl": g.stl_path.name if g.stl_path else None}
            if g.ok:
                item["result"] = g.result.to_dict()
                try:
                    item["csv"] = g.result.to_csv(request.keys)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
            out.append(item)
        summary = (summary_csv_text([g.result for g in analysed], request.keys,
                                    [f"grain_{g.label:0{width}d}" for g in analysed])
                   if analysed else "")
        text = _settings_text(job, request.voxel_size, request.units, request.source, {
            "Meshing": {"method": meshing_description(request.meshing, request.blur_sigma),
                        "grains left out": _left_out(request), "STL files kept": request.stl},
            "Analysis": {"principal dimensions": request.axes, "pores (cavities)": request.cavities,
                         "convex hull analysed instead": request.convex_hull,
                         "smoothing of the mesh": (f"Taubin, {request.smoothing} passes"
                                                   if request.smoothing else "none"),
                         "form classes (Zingg diagram)": f"{request.classification}: "
                         f"{FORM_CLASSIFICATIONS[request.classification]}",
                         "output units": request.output_units},
            "Result": {"grains analysed": len(analysed),
                       "grains skipped": sum(1 for g in grains if g.skipped),
                       "grains failed": sum(1 for g in grains if g.error)}})
        return {"grains": out, "summary_csv": summary, "segmentation": job.segmentation,
                "settings_text": text}

    @router.post("/jobs/{job_id}/meshes", summary="Mesh every grain (STL), without analysis")
    def meshes(job_id: str, request: MeshRequest) -> dict:
        """Writes the mesh of every grain of the segmented region, as the analysis would
        mesh it; fetch each with `/stl/{name}`. Replaces the meshes of an earlier export or
        analysis. Poll `/progress` meanwhile."""
        from .voxel import export_meshes

        job = opened(job_id)
        if job.labels is None:
            raise HTTPException(409, "Segment the scan first.")
        scan_reader = _grey_reader(job, request.meshing)
        start = time.monotonic()
        stl_dir = job.folder / STL_FOLDER

        def report(done, total):
            job.progress = {"stage": "meshing", "done": done, "total": total}

        with job.lock:
            shutil.rmtree(stl_dir, ignore_errors=True)
            try:
                grains = export_meshes(job.labels, request.voxel_size, stl_dir,
                                       label_classes=job.label_classes,
                                       min_voxels=request.min_voxels,
                                       exclude_border=request.exclude_border, progress=report,
                                       meshing=request.meshing, blur_sigma=request.blur_sigma,
                                       scan=scan_reader, ignored=job.ignored,
                                       grey_settings=job.segmentation
                                       if request.meshing == "grey" else None)
            except (ValueError, ImportError) as exc:
                raise HTTPException(422, str(exc)) from exc
            finally:
                job.progress = {"stage": "", "done": 0, "total": 0}
        if request.units not in UNIT_SCALES:
            raise HTTPException(422, f"Unknown units '{request.units}'.")
        text = _settings_text(job, request.voxel_size, request.units, request.source, {
            "Meshing": {"method": meshing_description(request.meshing, request.blur_sigma),
                        "smoothing": "none (STL files are written as meshed)",
                        "grains left out": _left_out(request),
                        "STL coordinates": f"in the unit of the voxel size ({request.units}), "
                                           "origin at the first voxel of the region"},
            "Result": {"meshes written": sum(1 for g in grains if g["stl"]),
                       "grains left out": sum(1 for g in grains if g["skipped"]),
                       "grains failed": sum(1 for g in grains if g["error"])}})
        return {"grains": grains, "seconds": round(time.monotonic() - start, 2),
                "settings_text": text}

    @router.get("/jobs/{job_id}/stl/{name}", summary="One grain's mesh (STL)",
                response_class=Response)
    def stl(job_id: str, name: str) -> Response:
        """The binary STL of a grain of the last analysis run with `stl: true`, by the name
        given in its `stl` field."""
        job = jobs.get(job_id)
        path = job.folder / STL_FOLDER / name
        if not _STL_NAME.match(name) or not path.is_file():
            raise HTTPException(404, "No such mesh; analyse with stl: true first.")
        return Response(path.read_bytes(), media_type="model/stl",
                        headers={"Cache-Control": "no-store"})

    @router.delete("/jobs/{job_id}", summary="Delete a scan job and its files")
    def delete_job(job_id: str) -> dict:
        jobs.delete(job_id)
        return {"deleted": job_id}

    return router
