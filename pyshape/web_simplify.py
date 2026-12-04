"""Simplify page of the browser interface: mesh reduction with a comparison (issue #48).

``POST /api/simplify`` prepares an uploaded mesh as the analysis does (shells
oriented, overlapping or nested shells united), reduces it with
:func:`pyshape.simplify_mesh`, optionally keeping its volume, centroid and
inertia exactly, analyses the full
and the reduced mesh with the same settings and returns both results, the
difference of every descriptor, previews of both meshes and, on request, the
reduced mesh as a binary STL file (base64). The page sends the files one by
one, so a batch is a series of requests.
"""
from __future__ import annotations

import base64
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Optional

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from . import __version__
from .analysis import AXES_LABELS, OUTPUT_UNITS, UNIT_SCALES, analyze_mesh, attach_source
from .form import FORM_CLASSIFICATIONS
from .io import write_stl
from .preprocess import prepare_solid, validate_mesh
from .simplify import MIN_FACES, PRESERVABLE, check_preserve, simplify_mesh

#: Largest target accepted by the page (more faces than that is not a reduction
#: worth a page; the library has no such limit).
MAX_TARGET_FACES = 10_000_000

TARGET_DOC = (f"Number of faces to reduce the mesh to (at least {MIN_FACES}). The reduction "
              "stops a few faces below it, or above it when no edge can be collapsed "
              "without changing the topology or exceeding `max_error`.")
PRESERVE_DOC = ("Comma-separated properties of the full mesh that the reduced mesh keeps "
                "exactly: any of `volume`, `centroid`, `inertia` (the inertia tensor about the "
                "centroid: principal moments and axes), or `none`. Default: all three. "
                "They are matched by moving the vertices slightly along the normals.")
MAX_ERROR_DOC = ("Largest error of a collapse, in the units of the file: the root mean square "
                 "distance from the new vertex to the planes of the original faces around "
                 "the collapsed edge. Empty: no limit.")


class ComparisonRow(BaseModel):
    key: str = Field(description="Metric key, as in `metrics`.")
    label: str = Field(description="Human-readable name.")
    group: str = Field(description="Group of the result.")
    unit: str = Field(description="Unit of both values, empty for dimensionless results.")
    original: Optional[float] = Field(description="Value for the full mesh.")
    reduced: Optional[float] = Field(description="Value for the reduced mesh.")
    difference: Optional[float] = Field(description="reduced − original; null for the "
                                        "vertex and face counts, whose change is the "
                                        "reduction itself.")
    relative: Optional[float] = Field(description="reduced / original − 1, for results with "
                                      "a unit (lengths, areas, volumes...); null for "
                                      "dimensionless ones, compared by `difference`.")


class SimplifyResponse(BaseModel):
    pyshape_version: str = Field(description="Version of pySHAPE that computed the results.")
    source_name: Optional[str] = Field(description="Uploaded file name, without folders.")
    faces_before: int = Field(description="Faces of the full mesh.")
    faces_after: int = Field(description="Faces of the reduced mesh.")
    target_faces: int = Field(description="The requested number of faces.")
    rounds: int = Field(description="Rounds of edge collapses.")
    max_collapse_error: float = Field(description="Largest error of a collapse made, in the "
                                      "units of the file (see `max_error`).")
    max_error: Optional[float] = Field(description="The requested limit, or null.")
    preserve: list[str] = Field(description="Properties asked to be kept.")
    preserved: list[str] = Field(description="Properties kept exactly (empty if the "
                                 "correction failed: see `correction_note`).")
    correction_residual: float = Field(description="Relative error of the kept properties "
                                       "left by the correction (about 1e-12 when exact).")
    correction_note: str = Field(description="Why the correction was not applied, or empty.")
    seconds: float = Field(description="Time of the reduction and correction.")
    original: dict = Field(description="All results of the full mesh, as `/api/analyze`.")
    reduced: dict = Field(description="All results of the reduced mesh, as `/api/analyze`.")
    comparison: list[ComparisonRow] = Field(description="Every result that is available for "
                                            "both meshes, with its difference.")
    preview_original: Optional[dict] = Field(None, description="With `include_preview`: "
                                             "triangles of the full mesh (at most 50 000, "
                                             "simplified for display when it has more).")
    preview_reduced: Optional[dict] = Field(None, description="With `include_preview`: "
                                            "triangles of the reduced mesh, in the same "
                                            "coordinates as `preview_original` (at most "
                                            "10 000, simplified for display when it has "
                                            "more).")
    stl_base64: Optional[str] = Field(None, description="With `include_stl`: the reduced mesh "
                                      "as an STL file (binary when the coordinates are exact "
                                      "in single precision, otherwise ASCII), base64-encoded, "
                                      "in the units of the uploaded file.")


#: Results that count the mesh elements: their change is the reduction, not an error.
COUNTS = ("n_vertices", "n_faces")


def comparison_rows(original, reduced) -> list[dict]:
    """Rows of :class:`ComparisonRow` for two :class:`~pyshape.AnalysisResult`."""
    by_key = {m.key: m for m in reduced.metrics}
    rows = []
    for metric in original.metrics:
        other = by_key.get(metric.key)
        if other is None or metric.value is None or other.value is None:
            continue
        a, b = float(metric.value), float(other.value)
        if metric.key in COUNTS:  # the reduction itself, not an error: no difference given
            rows.append({"key": metric.key, "label": metric.label, "group": metric.group,
                         "unit": metric.unit, "original": a, "reduced": b, "difference": None,
                         "relative": None})
            continue
        # Relative for sizes; positions (the centroid) and dimensionless results by difference.
        relative = ((b / a - 1) if metric.unit and a != 0 and not metric.key.startswith("centroid")
                    else None)
        rows.append({"key": metric.key, "label": metric.label, "group": metric.group,
                     "unit": metric.unit, "original": a, "reduced": b, "difference": b - a,
                     "relative": relative})
    return rows


def _stl_bytes(nodes: np.ndarray, faces: np.ndarray, name: str) -> bytes:
    with TemporaryDirectory(prefix="pyshape-") as directory:
        path = Path(directory) / "reduced.stl"
        write_stl(path, nodes, faces, name=name)
        return path.read_bytes()


MAX_ORIGINAL_PREVIEW_FACES = 50_000  # faces drawn of the original mesh (other previews: 5000)
MAX_REDUCED_PREVIEW_FACES = 10_000   # faces drawn of the reduced mesh


def _reduce_and_analyse(job: dict) -> dict:
    """Reduce the mesh and analyse both meshes (run in a worker process when the request
    asks for it); the arguments are those of :func:`simplify` below."""
    nodes, faces = validate_mesh(job["nodes"], job["faces"])
    settings = dict(units=job["units"], axes=job["axes"], output_units=job["output_units"],
                    classification=job["classification"])
    original = analyze_mesh(nodes, faces, **settings)
    start = time.perf_counter()
    # Reduce the solid that the analysis sees (shells oriented, overlapping or
    # nested shells united as with cavities="fill"), so that the kept
    # properties are those of the full mesh's results.
    solid = prepare_solid(nodes, faces, cavities="fill")
    out = simplify_mesh(solid.nodes, solid.faces, job["target_faces"], preserve=job["names"],
                        max_error=job["max_error"])
    seconds = time.perf_counter() - start
    reduced = analyze_mesh(out.nodes, out.faces, **settings)
    return {"nodes": nodes, "faces": faces, "original": original, "reduced": reduced,
            "out": out, "seconds": seconds}


def make_router(read_upload, preview, run_in_pool, docs: dict) -> APIRouter:
    """The ``/api/simplify`` route; ``read_upload``, ``preview`` and
    ``run_in_pool`` are the upload reader, preview builder and process-pool runner of
    :mod:`pyshape.web`, ``docs`` its
    descriptions of the shared form fields."""
    router = APIRouter()

    def choices(values) -> dict:
        return {"json_schema_extra": {"enum": list(values)}}

    @router.post(
        "/api/simplify", tags=["simplify"], summary="Reduce a mesh and compare its results",
        response_model=SimplifyResponse,
        responses={413: {"description": "Upload too large."},
                   415: {"description": "Unsupported file type."},
                   422: {"description": "Invalid settings or unreadable mesh."},
                   503: {"description": "A package needed for this file is missing."}},
    )
    def simplify(
        file: UploadFile = File(..., description=docs["file"]),
        target_faces: int = Form(..., ge=MIN_FACES, le=MAX_TARGET_FACES, description=TARGET_DOC),
        preserve: str = Form(",".join(PRESERVABLE), description=PRESERVE_DOC),
        max_error: Optional[float] = Form(None, ge=0, description=MAX_ERROR_DOC),
        units: str = Form("as-is", description=docs["units"], **choices(UNIT_SCALES)),
        axes: str = Form("pca", description=docs["axes"], **choices(AXES_LABELS)),
        output_units: str = Form("m", description=docs["output_units"],
                                 **choices(["same", *OUTPUT_UNITS])),
        classification: str = Form("angelidakis", description=docs["classification"],
                                   **choices(FORM_CLASSIFICATIONS)),
        include_preview: bool = Form(False, description="Add `preview_original` and "
                                     "`preview_reduced`."),
        include_stl: bool = Form(False, description="Add `stl_base64`: the reduced mesh."),
        parallel: bool = Form(False, description="Reduce and analyse in a pool of worker "
                              "processes (all cores but one) shared by the requests that "
                              "set this, so that several files sent at once use several "
                              "cores. The results are the same."),
    ) -> dict:
        """Reduces the mesh by quadric edge collapse (`pyshape.simplify_mesh`), corrects
        the properties in `preserve`, and analyses the full and the reduced mesh with the
        same settings (`pyshape.analyze_mesh`). The reduced mesh is analysed as returned
        in `stl_base64`."""
        try:
            names = check_preserve([p.strip() for p in preserve.split(",")
                                    if p.strip() and p.strip() != "none"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        geometry, name = read_upload(file)
        job = dict(nodes=geometry.nodes, faces=geometry.faces, units=units, axes=axes,
                   output_units=output_units, classification=classification,
                   target_faces=target_faces, names=names, max_error=max_error)
        try:
            done = run_in_pool(_reduce_and_analyse, job) if parallel else _reduce_and_analyse(job)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except ImportError as exc:
            raise HTTPException(503, str(exc)) from exc
        nodes, faces, out, seconds = done["nodes"], done["faces"], done["out"], done["seconds"]
        original, reduced = done["original"], done["reduced"]
        attach_source(original, geometry, name)
        attach_source(reduced, geometry, name)
        payload = {
            "pyshape_version": __version__, "source_name": name, "faces_before": len(faces),
            "faces_after": out.faces_after, "target_faces": target_faces,
            "rounds": out.rounds, "max_collapse_error": out.max_collapse_error,
            "max_error": max_error, "preserve": list(names), "preserved": list(out.preserved),
            "correction_residual": out.correction_residual,
            "correction_note": out.correction_note, "seconds": round(seconds, 3),
            "original": original.to_dict(), "reduced": reduced.to_dict(),
            "comparison": comparison_rows(original, reduced),
        }
        if include_preview:
            # Both previews in the frame of the full mesh, so that they line up.
            full = preview(nodes, faces, max_faces=MAX_ORIGINAL_PREVIEW_FACES)
            low, high = nodes.min(axis=0), nodes.max(axis=0)
            center, span = (low + high) / 2, float((high - low).max())
            payload["preview_original"] = full
            payload["preview_reduced"] = {
                "triangles": ((out.nodes[out.faces] - center) / span).tolist(),
                "total_faces": out.faces_after, "shown_faces": out.faces_after,
                "cavity_triangles": [],
            } if out.faces_after <= MAX_REDUCED_PREVIEW_FACES else preview(
                out.nodes, out.faces, max_faces=MAX_REDUCED_PREVIEW_FACES)
        if include_stl:
            stem = Path(name).stem or "particle"
            payload["stl_base64"] = base64.b64encode(
                _stl_bytes(out.nodes, out.faces, f"{stem} reduced to {out.faces_after} faces")
            ).decode("ascii")
        return payload

    return router
