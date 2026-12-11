"""Optional local HTTP API and HTML viewer; install ``pyshape-particles[web]``."""
from __future__ import annotations

import argparse
import atexit
import importlib.util
import json
import multiprocessing
import os
import re
import shutil
import socket
import struct
import sys
import threading
import time
import webbrowser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Optional

#: Modules the server needs (the ``web`` extra) and the packages that install them.
WEB_PACKAGES = {"fastapi": "fastapi", "uvicorn": "uvicorn",
                "python_multipart": "python-multipart"}


def missing_web_packages() -> list[str]:
    """The packages of ``WEB_PACKAGES`` that are not installed, by package name."""
    return [package for module, package in WEB_PACKAGES.items()
            if importlib.util.find_spec(module) is None]


def missing_web_message(missing: list[str]) -> str:
    """What to install, and with which Python, when the server's packages are missing."""
    names = ", ".join(missing)
    return (
        f"pySHAPE's browser interface needs {', '.join(WEB_PACKAGES.values())}, and the "
        f"Python that runs it ({sys.executable}) does not have {names}. Install "
        f"{'it' if len(missing) == 1 else 'them'} with:\n"
        f"  \"{sys.executable}\" -m pip install {' '.join(missing)}\n"
        "(or install pySHAPE with its web extra, pyshape-particles[web]), then start it again.")


def _started_as_command() -> bool:
    """True when run as ``pyshape-web`` or ``python -m pyshape.web``."""
    return __name__ == "__main__" or Path(sys.argv[0]).stem.lower() == "pyshape-web"


# Started as a command without the server's packages: a message instead of a
# traceback. Imported as a module, the imports below fail as before (an ASGI
# server other than uvicorn can serve ``app``).
if _started_as_command() and (_missing := missing_web_packages()):
    raise SystemExit(missing_web_message(_missing))

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .analysis import (
    AXES_LABELS, LENGTH_POWERS, OUTPUT_UNITS, UNIT_SCALES,
    AnalysisResult, analyze_mesh, attach_source, compute_metrics, convex_hull_mesh, scale_nodes,
)
from . import descriptors
from . import io as io_module
from .form import FORM_CLASSIFICATIONS
from .io import NATIVE_EXTENSIONS, SUPPORTED_EXTENSIONS, load_geometry
from .preprocess import CAVITY_MODES, prepare_solid

MAX_UPLOAD_BYTES = 32 * 1024 * 1024
MAX_PREVIEW_FACES = 5000
MAX_PREVIEW_POINTS = 20_000
# The web accepts the library formats except those that need a second file:
# the text .gltf, which usually keeps its buffers in separate files (the
# self-contained .glb is accepted), and TetGen's .ele, read with its .node file.
WEB_EXTENSIONS = tuple(e for e in SUPPORTED_EXTENSIONS if e not in (".gltf", ".ele"))
ACCEPTED = ", ".join(WEB_EXTENSIONS)  # for messages and /docs


# --- Documentation-only models: they describe the responses in /docs and
# /openapi.json; the endpoints keep returning the library's own dictionaries.

class MetricRecord(BaseModel):
    key: str = Field(description="Stable identifier, used in `keys` and in CSV files.")
    label: str = Field(description="Human-readable name.")
    value: Optional[float] = Field(description="Result, or null when unavailable (see `error`).")
    group: str = Field(description="Group shown in the interfaces, by what the descriptor depends on, e.g. \"Size and mass properties\" or \"Form from S, I, L (PCA box)\".")
    default_selected: bool = Field(description="Exported when no `keys` are given.")
    error: Optional[str] = Field(description="Why the value is unavailable, e.g. open mesh.")
    unit: str = Field(description="Unit of the value, empty for dimensionless results.")


class Preview(BaseModel):
    triangles: list[list[list[float]]] = Field(
        description="Triangles of the analysed surface for display, without the cavity "
        "walls, centred and scaled to unit size; simplified when the mesh has more than "
        f"{MAX_PREVIEW_FACES} faces.")
    total_faces: int = Field(description="Faces of the analysed mesh (after preparation: solid "
                             "union and, with `cavities=keep`, the cavity walls).")
    shown_faces: int = Field(description="Faces in `triangles`.")
    cavity_triangles: list[list[list[float]]] = Field(
        default_factory=list, description="With `cavities=keep`: the cavity walls, in the same "
        "coordinates as `triangles` (and not repeated there), oriented towards the cavity; "
        "empty otherwise.")
    points: list[list[float]] = Field(
        default_factory=list, description="For a point-cloud file: the points (at most "
        f"{MAX_PREVIEW_POINTS}, a regular subset when there are more), in the same "
        "coordinates as `triangles`; empty for other files.")


class AnalysisResponse(BaseModel):
    metrics: list[MetricRecord] = Field(description="All 35 results, in a fixed order.")
    source_name: Optional[str] = Field(description="Uploaded file name, without folders.")
    input_units: str = Field(description="Units of the coordinates in the file.")
    scale_factor: float = Field(description="Metres per input unit (1 for as-is).")
    axes_method: str = Field(description="How S, I and L were measured: pca, min_volume, "
                             "min_surface_area, min_sum_edges, aabb, inertia_ellipsoid, "
                             "fitted_ellipsoid or geometric_ellipsoid.")
    output_units: str = Field(description="Length unit of the results, or as-is.")
    output_scale: float = Field(description="Factor applied to lengths after conversion to metres.")
    reader: Optional[str] = Field(description="Reader of the file: `builtin-stl` (STL, built-in "
                                  "parser), `builtin-volume-mesh` (boundary of a tetrahedral "
                                  "mesh), `builtin-point-cloud` (convex hull of a point cloud), "
                                  "`trimesh` (other formats) or `trimesh-fallback` (an STL file "
                                  "rejected by the built-in parser and read by trimesh).")
    reader_version: Optional[str] = Field(description="trimesh version when trimesh read the "
                                          "file, otherwise null.")
    warnings: list[str] = Field(description="Notes about the input, e.g. why an STL file was "
                                "read by the trimesh fallback. Empty for most files.")
    cavities: str = Field(description="How nested closed shells were treated: `fill` (all "
                          "solid) or `keep` (even-odd rule: a shell inside one other shell is a "
                          "cavity, inside two a solid island).")
    convex_hull: bool = Field(False, description="True when the convex hull of the particle "
                              "was analysed instead of the particle.")
    form_classification: str = Field("angelidakis", description="How the Zingg diagram is "
                                     "divided into form classes: `angelidakis` (Angelidakis et "
                                     "al. 2022) or `zingg` (Zingg 1935).")
    form_class: Optional[str] = Field(None, description="flat, compact, bladed or elongated "
                                      "(None without S, I, L).")
    smoothing: int = Field(0, description="Taubin smoothing passes applied to the mesh "
                           "before the analysis (0: none; set for grains on the Scan page).")
    decimate: int = Field(0, description="Target number of faces of the mesh reduction before "
                          "the analysis (0: none).")
    decimated_from: int = Field(0, description="Number of faces before the reduction (0: the "
                                "mesh was not reduced); `n_faces` is the number analysed.")
    decimation_kept: list[str] = Field(default_factory=list, description="Properties of the "
                                       "full mesh that the reduced mesh keeps exactly: volume, "
                                       "centroid, inertia (empty if not reduced or not corrected).")
    source_details: dict[str, object] = Field(
        default_factory=dict, description="Where the particle comes from: for a grain of a "
        "labelled image or scan, its label, class, voxel size, meshing, voxel count, size in "
        "voxels and flags (`/api/scan`); empty for mesh files.")
    preview: Optional[Preview] = Field(None, description="Only with `include_preview=true`.")
    csv: Optional[str] = Field(None, description="Only with `include_csv=true`: the CSV text "
                               "that `/api/export` returns for the same request.")


class ErrorMessage(BaseModel):
    detail: str = Field(description="What went wrong.")


class HelpEntry(BaseModel):
    short: str = Field(description="One line, shown as a tooltip.")
    description: str = Field(description="A few sentences on what it is and how to read it.")
    formula: str = Field(description="Definition in plain text, empty when there is none.")
    depends_on: str = Field(description="What it needs, e.g. a closed mesh or the bounding box.")
    references: list[str] = Field(description="Keys of `references`.")


class Reference(BaseModel):
    citation: str = Field(description="Authors, year and source.")
    url: str = Field(description="DOI link, empty when not given.")


class DescriptorHelp(BaseModel):
    metrics: dict[str, HelpEntry] = Field(description="One entry per metric key.")
    controls: dict[str, HelpEntry] = Field(description="One entry per control of the "
                                           "interfaces, e.g. `input_units`, `axes`.")
    axes_methods: dict[str, HelpEntry] = Field(description="One entry per value of `axes`.")
    groups: dict[str, str] = Field(description="Optional line per result group; the part "
                                   "of a group name before ` (` is looked up too.")
    references: dict[str, Reference] = Field(description="Cited works, by key.")


class Health(BaseModel):
    status: str = Field(description="Always `ok` when the server is running.", examples=["ok"])


def _error(description: str) -> dict[str, object]:
    return {"model": ErrorMessage, "description": description}


UPLOAD_ERRORS = {
    413: _error(f"The file is larger than {MAX_UPLOAD_BYTES // 2**20} MiB."),
    415: _error(f"The file extension is not one of {ACCEPTED}, or a `.glb` file refers "
                "to external files (its buffers and images must be embedded)."),
    422: _error("Invalid mesh, unknown `units`, `axes`, `output_units`, `cavities` or metric "
                "key, or (with `cavities=keep`) a cavity that crosses the outer surface. "
                "For a missing `file` or a malformed field, `detail` is instead a list of "
                "validation errors."),
    503: _error("A package is missing: trimesh, to read formats other than STL, or the "
                "solid-union packages, for a mesh with several closed shells that must be "
                "merged (with `cavities=keep`, a solid with separate cavities needs none). "
                "Both come with `pyshape-particles[mesh]`."),
}

_POWER_TEXT = {1: "length", 2: "length²", 3: "length³", 5: "length⁵"}


def _metric_table() -> str:
    """Markdown table of every metric key, built from a reference tetrahedron."""
    nodes = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    faces = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]])
    rows = ["| Key | Result | Group | Unit | Exported by default | Description |",
            "| --- | --- | --- | --- | --- | --- |"]
    for metric in compute_metrics(nodes, faces):
        unit = _POWER_TEXT.get(LENGTH_POWERS.get(metric.key, 0), "–")
        rows.append(f"| `{metric.key}` | {metric.label} | {metric.group} | {unit} | "
                    f"{'yes' if metric.default_selected else 'no'} | "
                    f"{(descriptors.metric_help(metric.key) or {}).get('short', '')} |")
    return "\n".join(rows)


def _choices(values) -> dict[str, object]:
    return {"json_schema_extra": {"enum": list(values)}}


UNITS_DOC = ("Units of the coordinates in the file. `as-is` keeps them unchanged, and the "
             "results are then in the file's own units.")
AXES_DOC = ("How the principal dimensions S, I, L are measured: `pca` (box aligned with the "
            "principal directions, fast), `min_volume`, `min_surface_area` or `min_sum_edges` "
            "(box of minimum volume, surface area or S + I + L; orientation-independent, "
            "slower), `aabb` (box aligned with the coordinate axes of the file; depends on "
            "the orientation), `inertia_ellipsoid` (full axes of the "
            "ellipsoid with the same volume and principal moments of inertia), "
            "`fitted_ellipsoid` (area-weighted algebraic least-squares ellipsoid through the "
            "surface vertices, as SHAPE; may fail on elongated or flat particles) or "
            "`geometric_ellipsoid` (least squares on the distance from the surface to the "
            "ellipsoid; always an ellipsoid, hardly depends on the meshing). Ellipsoid axes "
            "are not enclosing dimensions.")
CAVITIES_DOC = ("How nested closed shells are treated: `fill` (default; every shell is "
                "solid, e.g. the spheres of a clump) or `keep` (even-odd rule: a shell inside "
                "one other shell is a cavity, inside two a solid island). With `keep`, volume, "
                "centroid, inertia and `surface_area` refer to the material, the form "
                "descriptors to the outer envelope, and `n_cavities`, `cavity_volume` and "
                "`porosity` are reported (with `fill` they are unavailable, with the reason).")
HULL_DOC = ("Analyse the convex hull of the particle instead of the particle (needs scipy). "
            "Every result then refers to the hull; its convexity is 1.")
OUTPUT_DOC = ("Length unit of the results: areas in its square, volumes in its cube, "
              "inertia per unit density in its fifth power. `same` follows `units`. "
              "Ignored when `units` is `as-is`.")
KEYS_DOC = ("Comma-separated metric keys to export, e.g. `volume,convexity` (see the table "
            "of metric keys above). Default: the keys exported by default. An unknown or "
            "unavailable key gives 422.")
FILE_DOC = (f"Mesh file, up to {MAX_UPLOAD_BYTES // 2**20} MiB: STL (ASCII or binary, read by "
            "pySHAPE's built-in parser, no extra package needed), or OBJ, PLY, OFF, GLB, 3MF or "
            "DAE (read by trimesh), a tetrahedral mesh (boundary of the tetrahedra) or a point "
            f"cloud (convex hull). The reader is chosen by the extension ({ACCEPTED}, any "
            "case) and returned as `reader`.")
CLASSIFICATION_DOC = ("Form classes of the Zingg diagram (S/I across, I/L up), returned as "
                      "`form_class`: `angelidakis` (Angelidakis et al. 2022, flatness or "
                      "elongation above 0.2; default) or `zingg` (Zingg 1935, S/I and I/L "
                      "divided at 2/3).")
SMOOTHING_DOC = ("Taubin smoothing passes applied to the mesh before the analysis (0: none, "
                 "up to 1000), e.g. about 20 for meshes built from voxels; `preview` shows the "
                 "smoothed surface.")

DECIMATE_DOC = ("Reduce a mesh with more faces than this to about this many faces before the "
                "analysis (quadric edge collapse after any smoothing; volume, centroid and "
                "inertia kept exactly), 0: no reduction (default). Faster for dense smooth meshes (not for voxel meshes); "
                "the surface area and the descriptors that use it then depend on the face "
                "count. `preview` shows the reduced surface. `/api/simplify` gives the "
                "reduced mesh and a comparison.")

API_DESCRIPTION = f"""
Three-dimensional particle shape analysis: the same results as the pySHAPE Python
library (`pyshape.analyze_file`), for programs written in any language.

**How to use it.** Send a mesh file as `multipart/form-data` to `/api/analyze` (JSON
records) or `/api/export` (CSV). Every request is independent; uploads are processed
in temporary files that are deleted afterwards, and nothing is stored on the server.

```
curl -F "file=@particle.stl" -F "units=mm" http://127.0.0.1:8000/api/analyze
curl -F "file=@particle.stl" -F "units=mm" -F "keys=volume,convexity" \\
     http://127.0.0.1:8000/api/export -o particle.csv
```

**Formats and limits.** {ACCEPTED} (any case), up to {MAX_UPLOAD_BYTES // 2**20} MiB.
STL is the native format: it is always read by pySHAPE's built-in parser, which needs
no extra package. If the parser rejects an STL file and trimesh is installed, trimesh
is tried: the response then has `reader: "trimesh-fallback"` and a `warnings` entry
with the parser's reason. The other formats are read by trimesh (`reader: "trimesh"`).
Each upload must be a
single self-contained file: the text glTF format (`.gltf`), whose buffers are usually
separate files, is not accepted (export `.glb`), and references of OBJ or DAE files
to other files (materials, textures) are not available. Every mesh is then prepared in
the same way (orientation of closed shells, solid union and, with `cavities=keep`, nested
shells as cavities). Volume-based results need a closed mesh; for open meshes they are
returned with `value: null` and an `error` instead of failing the request.

**Security.** The server is meant for local use. It has no authentication; do not expose
it to untrusted networks. Uploads other than STL are parsed by trimesh (version 5 or
later, which refuses references outside the upload's temporary folder).

The browser interface is at [/](/) (single particle) and [/batch](/batch) (a folder of
particles). Hover over a result or a control there for a one-line description, and
click a result's name for its definition, formula and references. The same texts are
served as JSON by `GET /api/descriptors`.

### Metric keys

{{table}}

Results are grouped by what they depend on. The labels and group of `axis_S`, `axis_I`
and `axis_L`, and the group of the indices computed from them, name the method chosen
with `axes` (shown here for `pca`). `n_cavities`, `cavity_volume` and `porosity` have
values only with `cavities=keep`. Units follow `units` and `output_units`.
"""


def _glb_external_references(path: Path) -> list[str]:
    """URIs of buffers and images that a GLB file loads from other files.

    Embedded data (the binary chunk, or ``data:`` URIs) is allowed; anything
    else would need files that are not part of the upload.
    """
    data = path.read_bytes()
    if data[:4] != b"glTF" or len(data) < 20:  # 12-byte header, then the JSON chunk
        raise ValueError("The file is not a binary glTF (.glb) file.")
    length, kind = struct.unpack_from("<II", data, 12)
    if kind != 0x4E4F534A:  # "JSON"
        raise ValueError("The GLB file has no JSON chunk.")
    try:
        document = json.loads(data[20:20 + length])
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"The JSON chunk of the GLB file is not valid: {exc}") from exc
    if not isinstance(document, dict):
        raise ValueError("The JSON chunk of the GLB file is not an object.")
    uris = []
    for group in ("buffers", "images"):
        for item in document.get(group) or []:
            uri = item.get("uri") if isinstance(item, dict) else None
            if isinstance(uri, str) and not uri.startswith("data:"):
                uris.append(uri)
    return uris


def _read_upload(file: UploadFile):
    """The mesh of an uploaded file and its name (without folders); HTTP errors
    for unsupported, empty, too large or unreadable files."""
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    # The reader is chosen by the extension (io.load_geometry); every mesh is
    # then prepared in the same way by analyze_mesh (prepare_mesh).
    extension = Path(name).suffix.lower()
    if extension not in WEB_EXTENSIONS:
        raise HTTPException(
            415, f"Unsupported file type '{extension or name}'. Accepted: {ACCEPTED}.")
    with TemporaryDirectory(prefix="pyshape-") as directory:
        # Keep the extension so that load_geometry picks the right reader. The
        # folder holds only this file, so references to other files cannot resolve.
        path = Path(directory) / f"mesh{extension}"
        size = 0
        with path.open("wb") as stream:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        413, f"Upload exceeds the {MAX_UPLOAD_BYTES // 2**20} MiB limit.")
                stream.write(chunk)
        if size == 0:
            raise HTTPException(422, "The uploaded file is empty.")
        if extension == ".glb":
            try:
                external = _glb_external_references(path)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            if external:
                raise HTTPException(
                    415, f"The {extension} file refers to external files ({', '.join(external)}), "
                    "which cannot be uploaded with it. Export the .glb with embedded buffers "
                    "and images.")
        try:
            geometry = load_geometry(path)
        except ImportError as exc:
            if extension not in io_module.TRIMESH_EXTENSIONS:  # e.g. SciPy for point clouds
                raise HTTPException(503, str(exc)) from exc
            if not io_module.HAS_TRIMESH:
                raise HTTPException(
                    503, f"Reading {extension} files needs trimesh, which is not installed on "
                    "the server. Install it with: pip install \"pyshape-particles[mesh]\"") from exc
            # trimesh is there, but its reader for this format needs another package
            # (e.g. pycollada for .dae).
            raise HTTPException(
                503, f"Reading {extension} files needs a package that is not installed on "
                f"the server: {exc}") from exc
        except ValueError as exc:  # includes io.STLParseError
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:  # third-party readers raise many exception types
            if extension in NATIVE_EXTENSIONS:
                raise
            raise HTTPException(
                422, f"Could not read the {extension} file: {type(exc).__name__}: {exc}") from exc
    return geometry, name


_POOL = None
_POOL_LOCK = threading.Lock()


def _run_in_pool(function, arguments: dict):
    """``function(arguments)`` in a pool of worker processes (shared by the requests that
    ask for it, so that several files are processed on several cores); in this process if
    the pool cannot start. ``function`` must be defined at the top level of a module."""
    global _POOL
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool

    from .voxel import default_workers

    with _POOL_LOCK:
        if _POOL is None:
            _POOL = ProcessPoolExecutor(  # not forked: the server has threads
                max_workers=default_workers(), mp_context=multiprocessing.get_context("spawn"))
            atexit.register(_POOL.shutdown, wait=False, cancel_futures=True)
        pool = _POOL
    try:
        return pool.submit(function, arguments).result()
    except BrokenProcessPool:
        with _POOL_LOCK:
            if _POOL is pool:
                _POOL = None
        return function(arguments)


def _run_analysis(arguments: dict):
    return analyze_mesh(**arguments)


def _analyze_upload(
    file: UploadFile, units: str, axes: str = "pca", output_units: str = "m",
    cavities: str = "fill", convex_hull: bool = False, classification: str = "angelidakis",
    smoothing: int = 0, decimate: int = 0, parallel: bool = False,
) -> tuple[AnalysisResult, np.ndarray, np.ndarray, Optional[np.ndarray]]:
    geometry, name = _read_upload(file)
    try:
        arguments = dict(
            nodes=geometry.nodes, faces=geometry.faces, units=units, axes=axes,
            output_units=output_units, cavities=cavities, convex_hull=convex_hull,
            classification=classification, smoothing=smoothing, decimate=decimate)
        result = _run_in_pool(_run_analysis, arguments) if parallel else _run_analysis(arguments)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ImportError as exc:
        raise HTTPException(503, str(exc)) from exc
    attach_source(result, geometry, name)  # file name, reader and load warnings
    nodes, faces = scale_nodes(geometry.nodes, units)[0], geometry.faces
    if smoothing:  # show the surface that was analysed
        from .smoothing import taubin_smooth

        nodes = taubin_smooth(nodes, faces, smoothing)
    if result.decimated_from:  # the reduced surface, as analysed
        from .simplify import simplify_mesh

        reduced = simplify_mesh(nodes, faces, decimate, preserve=result.decimation_kept)
        nodes, faces = reduced.nodes, reduced.faces
    if convex_hull:
        nodes, faces = convex_hull_mesh(nodes)
    points = None if geometry.points is None else scale_nodes(geometry.points, units)[0]
    return result, nodes, faces, points


def _cluster_vertices(nodes: np.ndarray, faces: np.ndarray, cells: int) -> tuple[np.ndarray, np.ndarray]:
    """Vertex-clustering simplification on a cells^3 grid (display only)."""
    lo = nodes.min(axis=0)
    size = float(np.ptp(nodes, axis=0).max()) / cells
    keys = np.floor((nodes - lo) / size).astype(np.int64)
    _, cluster = np.unique(keys, axis=0, return_inverse=True)
    cluster = cluster.ravel()
    counts = np.bincount(cluster)
    centers = np.stack([np.bincount(cluster, weights=nodes[:, k]) for k in range(3)], axis=1)
    centers /= counts[:, None]
    mapped = cluster[faces]
    keep = (mapped[:, 0] != mapped[:, 1]) & (mapped[:, 1] != mapped[:, 2]) & (mapped[:, 0] != mapped[:, 2])
    mapped = mapped[keep]
    _, unique = np.unique(np.sort(mapped, axis=1), axis=0, return_index=True)
    return centers, mapped[np.sort(unique)]


def _simplified(nodes: np.ndarray, faces: np.ndarray, budget: int) -> np.ndarray:
    """Triangle coordinates of ``faces``, simplified to at most ``budget`` faces.

    Vertex clustering (finest grid that keeps at most ``budget`` faces) keeps a
    closed surface closed; evenly sampled faces are the fallback.
    """
    if len(faces) <= budget:
        return nodes[faces]
    best = None
    low, high = 2, 1024
    while low <= high:
        cells = (low + high) // 2
        candidate = _cluster_vertices(nodes, faces, cells)
        if 0 < len(candidate[1]) <= budget:
            best, low = candidate, cells + 1
        else:
            high = cells - 1
    if best is not None:
        return best[0][best[1]]
    return nodes[faces[np.linspace(0, len(faces) - 1, budget, dtype=int)]]


def _preview(nodes: np.ndarray, faces: np.ndarray, cavities: str = "fill",
             points: Optional[np.ndarray] = None,
             max_faces: Optional[int] = None) -> dict[str, object]:
    """Triangles for the browser preview, simplified when the mesh is large.

    The outer surface and, with ``cavities="keep"``, the cavity walls are
    simplified separately (at most ``max_faces`` faces in total, shared in
    proportion to their face counts). Calculations always use the full mesh.
    The points of a point cloud (``points``, same units as ``nodes``) are added in
    the same coordinates, at most MAX_PREVIEW_POINTS of them.
    """
    max_faces = MAX_PREVIEW_FACES if max_faces is None else max_faces
    solid = prepare_solid(nodes, faces, cavities=cavities)
    nodes = solid.nodes
    outer, walls = solid.faces[~solid.cavity_faces], solid.faces[solid.cavity_faces]
    total = len(solid.faces)
    wall_budget = int(round(max_faces * len(walls) / total)) if len(walls) else 0
    outer_tri = _simplified(nodes, outer, max_faces - wall_budget)
    wall_tri = _simplified(nodes, walls, max(wall_budget, 1)) if len(walls) else np.zeros((0, 3, 3))
    mins, maxs = nodes.min(axis=0), nodes.max(axis=0)
    center = (mins + maxs) / 2.0
    span = float((maxs - mins).max())
    shown_points = np.zeros((0, 3))
    if points is not None:
        step = -(-len(points) // MAX_PREVIEW_POINTS)
        shown_points = (points[::step] - center) / span
    return {
        "points": shown_points.tolist(),
        "triangles": ((outer_tri - center) / span).tolist(),
        "cavity_triangles": ((wall_tri - center) / span).tolist(),
        "total_faces": total,
        "shown_faces": len(outer_tri) + len(wall_tri),
    }


DOCS_SITE = "https://deustofoam.github.io/pySHAPE/"


def docs_url(version: str = __version__) -> str:
    """The documentation of this version on the site: ``.../X.Y/`` (one per release)."""
    match = re.match(r"(\d+)\.(\d+)", version)
    return f"{DOCS_SITE}{match.group(1)}.{match.group(2)}/" if match else DOCS_SITE


def create_app() -> FastAPI:
    """Create an ASGI app; no server is started when importing this module."""
    from contextlib import asynccontextmanager

    from .web_scan import ScanJobs, make_router

    scan_jobs = ScanJobs()

    @asynccontextmanager
    async def lifespan(_app):
        yield
        scan_jobs.close()  # delete every scan job folder when the server stops

    application = FastAPI(
        lifespan=lifespan,
        title="pySHAPE API",
        version=__version__,
        description=API_DESCRIPTION.replace("{table}", _metric_table()),
        license_info={"name": "GPL-3.0", "url": "https://www.gnu.org/licenses/gpl-3.0.html"},
        openapi_tags=[
            {"name": "analysis", "description": "Analyse an uploaded mesh file."},
            {"name": "scan", "description": "Segment and analyse the grains of a µCT scan or "
                                            "a labelled 3D image, uploaded slice by slice."},
            {"name": "simplify", "description": "Reduce a mesh to fewer faces and compare its "
                                                "results with those of the full mesh."},
            {"name": "help", "description": "Descriptions of the results and controls."},
            {"name": "service", "description": "Server status."},
        ],
    )
    static = Path(__file__).with_name("static")
    application.mount("/static", StaticFiles(directory=static), name="static")

    @application.middleware("http")
    async def revalidate_pages(request, call_next):
        # Pages and their scripts are revalidated on every load (cheap, local), so a
        # browser never keeps running an outdated script after pySHAPE is updated.
        response = await call_next(request)
        if request.url.path.startswith("/static/") or request.url.path in ("/", "/batch", "/scan",
                                                                                  "/simplify"):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    def _page(path) -> HTMLResponse:
        """An HTML page with its placeholders replaced: the package version, and the link to
        the documentation site of this version (X.Y, as deployed for every release)."""
        html = (path.read_text(encoding="utf-8").replace("{{version}}", __version__)
                .replace("{{docs_url}}", docs_url()))
        return HTMLResponse(html, headers={"Cache-Control": "no-cache"})

    @application.get("/", include_in_schema=False)
    def index() -> HTMLResponse:
        return _page(static / "index.html")

    @application.get("/batch", include_in_schema=False)
    def batch() -> HTMLResponse:
        return _page(static / "batch.html")

    @application.get("/scan", include_in_schema=False)
    def scan() -> HTMLResponse:
        return _page(static / "scan.html")

    @application.get("/simplify", include_in_schema=False)
    def simplify_page() -> HTMLResponse:
        return _page(static / "simplify.html")

    application.state.scan_jobs = scan_jobs
    application.include_router(make_router(scan_jobs))
    from .web_simplify import make_router as make_simplify_router

    application.include_router(make_simplify_router(
        _read_upload, _preview, _run_in_pool, {"file": FILE_DOC, "units": UNITS_DOC, "axes": AXES_DOC,
                                 "output_units": OUTPUT_DOC,
                                 "classification": CLASSIFICATION_DOC}))

    @application.get(
        "/api/health", tags=["service"], summary="Check that the server is running",
        response_model=Health,
    )
    def health() -> dict[str, str]:
        """Returns `{"status": "ok"}`; use it to wait for the server to start."""
        return {"status": "ok"}

    @application.get(
        "/api/descriptors", tags=["help"],
        summary="Descriptions of the results and controls",
        response_model=DescriptorHelp,
    )
    def descriptor_help() -> dict[str, object]:
        """Returns the help texts of the interfaces: for every metric key and control a
        one-line `short` text, a `description`, the `formula`, what it `depends_on` and
        its `references`. Help is keyed by metric key, never by label or group."""
        return descriptors.as_dict()

    @application.post(
        "/api/analyze", tags=["analysis"], summary="Analyse a mesh file (JSON results)",
        responses={200: {"model": AnalysisResponse, "description": "All results of the particle."},
                   **UPLOAD_ERRORS},
    )
    def analyze(
        file: UploadFile = File(..., description=FILE_DOC),
        units: str = Form("as-is", description=UNITS_DOC, **_choices(UNIT_SCALES)),
        include_preview: bool = Form(False, description="Add `preview`: simplified "
                                     "triangles of the analysed surface (and, with "
                                     "`cavities=keep`, of the cavity walls), for display."),
        axes: str = Form("pca", description=AXES_DOC, **_choices(AXES_LABELS)),
        output_units: str = Form("m", description=OUTPUT_DOC,
                                 **_choices(["same", *OUTPUT_UNITS])),
        include_csv: bool = Form(False, description="Add `csv`: the CSV text that "
                                 "`/api/export` would return, so one request gives both."),
        keys: Optional[str] = Form(None, description="With `include_csv`: " + KEYS_DOC),
        cavities: str = Form("fill", description=CAVITIES_DOC, **_choices(CAVITY_MODES)),
        convex_hull: bool = Form(False, description=HULL_DOC),
        classification: str = Form("angelidakis", description=CLASSIFICATION_DOC,
                                   **_choices(FORM_CLASSIFICATIONS)),
        smoothing: int = Form(0, ge=0, le=1000, description=SMOOTHING_DOC),
        decimate: int = Form(0, ge=0, le=10_000_000, description=DECIMATE_DOC),
        parallel: bool = Form(False, description="Analyse in a pool of worker processes "
                              "(all cores but one) shared by the requests that set this, so "
                              "that several files sent at once use several cores. The "
                              "results are the same."),
    ) -> dict[str, object]:
        """Returns every result of the particle as a record with key, label, group,
        value, unit and, when unavailable, the reason, together with the units and
        method used. The records match `pyshape.analyze_file(...).to_dict()`."""
        result, nodes, faces, points = _analyze_upload(
            file, units, axes, output_units, cavities, convex_hull, classification, smoothing,
            decimate, parallel)
        payload = result.to_dict()
        if include_preview:
            payload["preview"] = _preview(nodes, faces, cavities, points)
        if include_csv:
            try:
                payload["csv"] = result.to_csv(None if keys is None else keys.split(","))
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        return payload

    @application.post(
        "/api/export", tags=["analysis"], summary="Analyse a mesh file (CSV download)",
        response_class=Response,
        responses={
            200: {"description": "CSV with columns parameter, value, unit. The first rows "
                                 "name the source file and its reader (`reader`, and "
                                 "`reader_version` when trimesh read it), then one `warning` "
                                 "row per warning, then the results.",
                  "content": {"text/csv": {"schema": {"type": "string"}, "example":
                      "parameter,value,unit\nsource_file,particle.stl,\nreader,builtin-stl,\n"
                      "volume,0.1666666666666667,mm^3\nconvexity,1.0,\n"}}},
            **UPLOAD_ERRORS,
        },
    )
    def export(
        file: UploadFile = File(..., description=FILE_DOC),
        units: str = Form("as-is", description=UNITS_DOC, **_choices(UNIT_SCALES)),
        keys: Optional[str] = Form(None, description=KEYS_DOC),
        axes: str = Form("pca", description=AXES_DOC, **_choices(AXES_LABELS)),
        output_units: str = Form("m", description=OUTPUT_DOC,
                                 **_choices(["same", *OUTPUT_UNITS])),
        cavities: str = Form("fill", description=CAVITIES_DOC, **_choices(CAVITY_MODES)),
        convex_hull: bool = Form(False, description=HULL_DOC),
        classification: str = Form("angelidakis", description=CLASSIFICATION_DOC,
                                   **_choices(FORM_CLASSIFICATIONS)),
        smoothing: int = Form(0, ge=0, le=1000, description=SMOOTHING_DOC),
        decimate: int = Form(0, ge=0, le=10_000_000, description=DECIMATE_DOC),
    ) -> Response:
        """Returns the selected results as a CSV file (`results.csv`), as written by
        `AnalysisResult.to_csv`. Units use plain ASCII (`mm^2`, `um`)."""
        result, *_ = _analyze_upload(file, units, axes, output_units, cavities, convex_hull,
                                       classification, smoothing, decimate)
        try:
            text = result.to_csv(None if keys is None else keys.split(","))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return Response(
            text,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="results.csv"'},
        )

    return application


app = create_app()


DEFAULT_PORT = 8000
# Without --port: 8000, or the first free port after it (issue #12).
PORT_TRIES = 100


def _bind(host: str, port: int) -> socket.socket:
    """Listening socket on ``host:port``; OSError if the port is in use."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if os.name != "nt":
            # Restart at once after a stop (TIME_WAIT); on Linux and macOS this
            # never shares a port that another server listens on. On Windows
            # SO_REUSEADDR would, so it is not set there.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(2048)
    except OSError:
        sock.close()
        raise
    sock.set_inheritable(True)
    return sock


def bind_server_socket(host: str, port: Optional[int]) -> socket.socket:
    """Socket for the server: ``port``, or with ``None`` the first free port from 8000.

    An explicit port that is in use raises ``SystemExit`` with a message, so a
    chosen address never changes silently.
    """
    if port is not None:
        try:
            return _bind(host, port)
        except OSError as error:
            raise SystemExit(
                f"pySHAPE cannot use port {port} on {host}: {error.strerror or error}. "
                "Another program, or pySHAPE itself, may be using it. Choose another "
                "port with --port, or leave --port out to use the first free port "
                f"from {DEFAULT_PORT}.") from None
    last: Optional[OSError] = None
    for candidate in range(DEFAULT_PORT, DEFAULT_PORT + PORT_TRIES):
        try:
            return _bind(host, candidate)
        except OSError as error:
            last = error
    try:
        return _bind(host, 0)  # any free port, chosen by the system
    except OSError as error:
        raise SystemExit(f"pySHAPE cannot listen on {host}: {error.strerror or error}") from last


def browser_url(host: str, port: int) -> str:
    """Address to open in a browser for a server listening on ``host:port``."""
    if host in ("0.0.0.0", ""):
        host = "127.0.0.1"
    elif host == "::":
        host = "::1"
    return f"http://[{host}]:{port}/" if ":" in host else f"http://{host}:{port}/"


def can_open_browser() -> bool:
    """False where a browser would open in the terminal or not at all.

    On Linux and other Unix systems (not macOS) without a graphical session,
    :mod:`webbrowser` falls back to text browsers such as lynx, which would
    take over the terminal that runs the server.
    """
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def start_message(url: str, *, port_note: str = "", browser: str = "") -> str:
    """Lines printed once the server is ready: where it is, how to stop and restart it."""
    # PYSHAPE_START_COMMAND: set by launchers, e.g. start.bat or start.sh of the portable archives.
    command = (os.environ.get("PYSHAPE_START_COMMAND")
               or ("pyshape-web" if shutil.which("pyshape-web")
                   else "python -m pyshape.web (the pyshape-web command is not on PATH)"))
    lines = [f"pySHAPE {__version__}: the browser interface is running at {url}"]
    if port_note:
        lines.append(f"  {port_note}")
    if browser:
        lines.append(f"  {browser}")
    lines += [
        "  Keep this window open while you use it; press Ctrl+C here to stop it.",
        f"  To start it again: {command}",
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> None:
    """Serve locally by default; remote deployment needs separate hardening."""
    import uvicorn

    parser = argparse.ArgumentParser(description="pySHAPE local API and browser viewer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=None,
                        help=f"port to listen on; default: {DEFAULT_PORT}, or the first free "
                             "port after it")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the interface in the browser at start")
    parser.add_argument("--work-dir", default=None,
                        help="folder for the temporary files of the Scan page (uploaded slices, "
                             "labels); default: .pyshape-temp in the current folder")
    args = parser.parse_args(argv)
    if args.work_dir:
        os.environ["PYSHAPE_WORK_DIR"] = str(Path(args.work_dir).resolve())
    sock = bind_server_socket(args.host, args.port)
    port = sock.getsockname()[1]
    url = browser_url(args.host, port)
    port_note = ""
    if args.port is None and port != DEFAULT_PORT:
        port_note = f"(port {DEFAULT_PORT} is in use, so it uses port {port})"
    server = uvicorn.Server(uvicorn.Config("pyshape.web:app", host=args.host, port=port))

    def announce() -> None:
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        if args.no_browser:
            browser = "Open this address in a browser."
        elif not can_open_browser():
            browser = "No graphical session: open this address in a browser."
        else:
            try:
                opened = webbrowser.open(url)
            except Exception:  # a broken browser setup must not stop the server
                opened = False
            browser = ("Opened in your browser; if it does not show, open this address."
                       if opened else "Could not open a browser: open this address in one.")
        print(start_message(url, port_note=port_note, browser=browser), flush=True)

    threading.Thread(target=announce, name="pyshape-announce", daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        sock.close()


if __name__ == "__main__":
    main()
