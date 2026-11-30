"""HTTP API of the Scan page: µCT scans and labelled images in the browser (#1).

A scan is too large for one upload, so the browser creates a **job** and sends
the slices one request at a time (each under the upload limit of the other
pages) into a temporary folder of the job. The server then reads only what
each step needs: a section for the preview, a sample for the histogram, the
chosen region for the segmentation. The job folder is deleted when the
browser deletes the job, when the job has been idle for
:data:`JOB_IDLE_SECONDS`, and when the server stops. The server never reads a
path given in a request: files are stored under numbered names.
"""
from __future__ import annotations

import math
import re
import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .analysis import OUTPUT_UNITS, UNIT_SCALES
from .bounding import AXES_METHODS
from .preprocess import CAVITY_MODES

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_JOB_BYTES = 64 * 1024 ** 3
MAX_JOBS = 4
JOB_IDLE_SECONDS = 3 * 3600
SCAN_EXTENSIONS = (".tif", ".tiff", ".npy")
_JOB_ID = re.compile(r"^[0-9a-f]{32}$")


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
    progress: dict = field(default_factory=lambda: {"stage": "", "done": 0, "total": 0})
    lock: threading.Lock = field(default_factory=threading.Lock)


class ScanJobs:
    """The jobs of one server, in a private temporary folder."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="pyshape-scan-"))
        self.jobs: dict[str, ScanJob] = {}
        self.guard = threading.Lock()

    def expire(self) -> None:
        now = time.monotonic()
        with self.guard:
            for job_id in [j for j, job in self.jobs.items()
                           if now - job.touched > JOB_IDLE_SECONDS and not job.lock.locked()]:
                self._drop(job_id)

    def _drop(self, job_id: str) -> None:
        job = self.jobs.pop(job_id, None)
        if job is not None:
            shutil.rmtree(job.folder, ignore_errors=True)

    def create(self) -> ScanJob:
        self.expire()
        with self.guard:
            if len(self.jobs) >= MAX_JOBS:
                raise HTTPException(429, f"At most {MAX_JOBS} scans can be open at once; close "
                                         "another Scan page or wait until its job expires.")
            job_id = uuid.uuid4().hex
            folder = self.root / job_id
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
        shutil.rmtree(self.root, ignore_errors=True)


# --- request and response models -------------------------------------------------

class JobCreated(BaseModel):
    job_id: str = Field(description="Identifier of the job, used in every other request.")


class Upload(BaseModel):
    files: int = Field(description="Files received so far.")
    bytes: int = Field(description="Bytes received so far.")


class Histogram(BaseModel):
    edges: list[float] = Field(description="Bin edges (one more than `counts`).")
    counts: list[int] = Field(description="Voxels per bin, from a sample of up to 16 slices.")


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
    exclude_border: bool = False
    min_voxels: int = Field(1, ge=1)
    keys: Optional[list[str]] = None


class Progress(BaseModel):
    stage: str
    done: int
    total: int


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


def _step(shape2d, max_size: int) -> int:
    return max(1, math.ceil(max(shape2d) / max_size))


def _binary(array: np.ndarray, dtype: str, step: int) -> Response:
    array = np.ascontiguousarray(array, dtype=dtype)
    return Response(array.tobytes(), media_type="application/octet-stream", headers={
        "X-Height": str(array.shape[0]), "X-Width": str(array.shape[1]), "X-Step": str(step),
        "Cache-Control": "no-store"})


def _section_shape(shape, axis: str):
    nz, ny, nx = shape
    return {"z": (ny, nx), "y": (nz, nx), "x": (nz, ny)}[axis]


def make_router(jobs: ScanJobs) -> APIRouter:
    router = APIRouter(prefix="/api/scan", tags=["scan"])

    def require_extra():
        try:
            import skimage  # noqa: F401
            import tifffile  # noqa: F401
        except ImportError as exc:
            raise HTTPException(503, "Scans need scikit-image and tifffile on the server: "
                                     "pip install \"pyshape[voxel]\"") from exc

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
        low, high = np.percentile(values, [0.1, 99.9])
        if high <= low:
            high = low + 1
        counts, edges = np.histogram(values, bins=256, range=(low, high))
        threshold = None
        if kind == "scan":
            from skimage.filters import threshold_otsu

            threshold = float(threshold_otsu(values[(values >= low) & (values <= high)]))
        window = [float(v) for v in np.percentile(values, [0.5, 99.5])]
        return {"shape": list(source.shape), "dtype": str(source.dtype), "format": source.format,
                "files": len(source.files), "kind": kind, "notes": source.notes,
                "window": window, "suggested_threshold": threshold,
                "histogram": {"edges": edges.tolist(), "counts": counts.tolist()}}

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
        voxel, with the size in the headers `X-Height` and `X-Width`."""
        job = opened(job_id)
        step = _step(_section_shape(job.source.shape, axis), max_size)
        return _binary(job.source.section(axis, index, step), "<f4", step)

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
        step = _step(_section_shape(shape, axis), max_size)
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
        return _binary(full[::step, ::step], "<u4", step)

    @router.post("/jobs/{job_id}/segment", summary="Segment the scan (or read the labels)",
                 response_model=SegmentResponse)
    def segment(job_id: str, request: SegmentRequest) -> dict:
        """Reads the chosen region and labels its grains: by the grey-level classes for a
        scan, or as they are for a labelled image (no classes)."""
        from .segment import segment_volume
        from .voxel import _as_labels, _voxel_size

        job = opened(job_id)
        start = time.monotonic()
        try:
            size = _voxel_size(request.voxel_size)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        crop = _crop(request.crop, job.source.shape)
        with job.lock:
            job.progress = {"stage": "reading", "done": 0, "total": 1}
            try:
                volume = job.source.read(crop)
                if request.classes:
                    job.progress = {"stage": "segmenting", "done": 0, "total": 1}
                    result = segment_volume(
                        volume, [c.model_dump() for c in request.classes], voxel_size=size,
                        smooth_sigma=request.smooth_sigma, min_region=request.min_region,
                        split=request.split, h=request.h, min_voxels=request.min_voxels,
                        refine_levels=request.refine_levels)
                    job.labels, job.label_classes, job.ignored = (
                        result.labels, result.label_classes, result.ignored)
                    counts, settings = result.counts, result.settings
                else:
                    job.labels = _as_labels(volume, "labels")
                    job.label_classes, job.ignored = None, None
                    present = np.unique(job.labels)
                    counts = {"labels": int((present > 0).sum())}
                    settings = {"labelled_image": True}
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            finally:
                job.progress = {"stage": "", "done": 0, "total": 0}
            job.crop = crop
            job.segmentation = settings
        grains = len(job.label_classes) if job.label_classes is not None else counts["labels"]
        return {"grains": grains, "counts": counts,
                "crop": [[s.start, s.stop] for s in crop], "settings": settings,
                "seconds": round(time.monotonic() - start, 2)}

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
        from .voxel import analyze_labels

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

        def report(done, total, grain):
            job.progress = {"stage": "analysing", "done": done, "total": total}

        with job.lock:
            try:
                grains = analyze_labels(
                    job.labels, request.voxel_size, units=request.units,
                    output_units=request.output_units, axes=request.axes,
                    cavities=request.cavities, convex_hull=request.convex_hull,
                    min_voxels=request.min_voxels, exclude_border=request.exclude_border,
                    label_classes=job.label_classes, ignored=job.ignored,
                    source_name=source_name, progress=report)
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
                    "result": None, "csv": None}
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
        return {"grains": out, "summary_csv": summary, "segmentation": job.segmentation}

    @router.delete("/jobs/{job_id}", summary="Delete a scan job and its files")
    def delete_job(job_id: str) -> dict:
        jobs.delete(job_id)
        return {"deleted": job_id}

    return router
