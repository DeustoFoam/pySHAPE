"""Simplify page and POST /api/simplify (issue #48, step 3)."""
import base64

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("python_multipart")
from fastapi.testclient import TestClient

from pyshape import analyze_mesh, load_geometry, simplify_mesh, web
from pyshape.io import write_stl

from test_simplify import _bumpy


@pytest.fixture
def client():
    with TestClient(web.create_app()) as client:
        yield client


@pytest.fixture
def bumpy_stl(tmp_path):
    nodes, faces = _bumpy(4)  # 5120 faces
    path = tmp_path / "bumpy.stl"
    write_stl(path, nodes, faces)
    return path


def _post(client, path, **data):
    return client.post("/api/simplify", files={"file": (path.name, path.read_bytes())},
                       data={key: str(value) for key, value in data.items()})


def test_page_and_navigation(client):
    page = client.get("/simplify")
    assert page.status_code == 200 and 'id="simplify-form"' in page.text
    assert "webkitdirectory" in page.text and 'id="recursive"' in page.text
    assert client.get("/static/simplify.js").status_code == 200
    for path in ("/", "/batch", "/scan", "/simplify"):
        assert 'href="/simplify"' in client.get(path).text, path


def test_reduces_corrects_and_compares_as_the_library(client, bumpy_stl):
    payload = _post(client, bumpy_stl, target_faces=800, units="mm", include_preview="true",
                    include_stl="true").json()
    geometry = load_geometry(bumpy_stl)
    expected = simplify_mesh(geometry.nodes, geometry.faces, 800,
                             preserve=("volume", "centroid", "inertia"))
    assert payload["faces_before"] == 5120 and payload["faces_after"] == expected.faces_after
    assert payload["preserved"] == ["volume", "centroid", "inertia"]
    assert payload["correction_residual"] < 1e-9 and payload["pyshape_version"]
    rows = {row["key"]: row for row in payload["comparison"]}
    assert abs(rows["volume"]["relative"]) < 1e-9
    assert rows["n_faces"]["original"] == 5120 and rows["n_faces"]["reduced"] == expected.faces_after
    for key in ("n_faces", "n_vertices"):  # the reduction itself, not an error
        assert rows[key]["difference"] is None and rows[key]["relative"] is None
    assert rows["convexity"]["relative"] is None  # dimensionless: compared by difference
    assert rows["centroid_x"]["relative"] is None
    reduced = analyze_mesh(expected.nodes, expected.faces, units="mm").values
    assert rows["surface_area"]["reduced"] == pytest.approx(reduced["surface_area"], rel=1e-6)
    assert payload["original"]["input_units"] == "mm" == payload["reduced"]["input_units"]
    assert payload["reduced"]["source_name"] == "bumpy.stl"
    # The STL is the reduced mesh, in the units of the file.
    stl = base64.b64decode(payload["stl_base64"])
    out = bumpy_stl.with_name("back.stl")
    out.write_bytes(stl)
    back = load_geometry(out)
    assert len(back.faces) == expected.faces_after
    np.testing.assert_allclose(np.sort(back.nodes, axis=0), np.sort(expected.nodes, axis=0),
                               atol=1e-12)
    assert len(payload["preview_reduced"]["triangles"]) == expected.faces_after
    assert payload["preview_original"]["total_faces"] == 5120


def test_without_correction_and_with_a_limit(client, bumpy_stl):
    plain = _post(client, bumpy_stl, target_faces=500, preserve="none").json()
    assert plain["preserve"] == [] and plain["preserved"] == []
    assert "preview_original" not in plain or plain["preview_original"] is None
    assert plain["stl_base64"] is None
    # On this mesh few collapses exceed a quarter of the largest error, so the
    # limit must be tighter to stop the reduction well above the target.
    limit = plain["max_collapse_error"] / 20
    limited = _post(client, bumpy_stl, target_faces=500, preserve="volume",
                    max_error=limit).json()
    assert limited["faces_after"] > plain["faces_after"]
    assert 0 < limited["max_collapse_error"] <= limit and limited["max_error"] == limit
    assert limited["preserved"] == ["volume"]


def test_several_shells_are_prepared_and_kept(client, tmp_path):
    """Nested shells are filled as in the analysis, so the reduced mesh keeps the
    volume of the analysed solid and is a single closed surface."""
    pytest.importorskip("manifold3d")  # the shells are united (pyshape-particles[mesh])
    nodes, faces = _bumpy(4)
    path = tmp_path / "nested.stl"
    write_stl(path, np.vstack([nodes, 0.5 * nodes]), np.vstack([faces, faces + len(nodes)]))
    payload = _post(client, path, target_faces=1000, include_stl="true").json()
    assert payload["faces_before"] == 2 * len(faces)
    assert payload["preserved"] == ["volume", "centroid", "inertia"]
    rows = {row["key"]: row for row in payload["comparison"]}
    assert abs(rows["volume"]["relative"]) < 1e-9
    assert abs(rows["inertia_I1"]["relative"]) < 1e-9
    back = tmp_path / "back.stl"
    back.write_bytes(base64.b64decode(payload["stl_base64"]))
    reduced = load_geometry(back)
    assert len(reduced.faces) == payload["faces_after"] <= 1000
    # The inner shell (ellipsoidal radius about 0.5; the outer one about 1) is gone.
    assert np.linalg.norm(reduced.nodes / [3.0, 2.0, 1.0], axis=1).min() > 0.75


@pytest.mark.parametrize("data", [{"target_faces": 3}, {"target_faces": 100, "preserve": "mass"},
                                  {"target_faces": 100, "max_error": -1},
                                  {"target_faces": 100, "units": "furlong"}, {}])
def test_invalid_settings(client, bumpy_stl, data):
    assert _post(client, bumpy_stl, **data).status_code == 422


def test_documented_in_openapi(client):
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/api/simplify"]["post"]
    assert operation["summary"] and operation["description"]
    body = schema["components"]["schemas"]["Body_simplify_api_simplify_post"]["properties"]
    assert all(field.get("description") for field in body.values())
    response = schema["components"]["schemas"]["SimplifyResponse"]["properties"]
    assert all(field.get("description") for field in response.values())
