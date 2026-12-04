"""Uploads of every supported mesh format to the web API and pages."""
import base64
import csv
import io
import json
import re
import struct
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("python_multipart")
from fastapi.testclient import TestClient

from pyshape import io as pyshape_io
from pyshape import web

STATIC = Path(web.__file__).with_name("static")


@pytest.fixture
def client():
    with TestClient(web.create_app()) as client:
        yield client


def _mesh_bytes(cube_mesh, file_type):
    trimesh = pytest.importorskip("trimesh")
    nodes, faces = cube_mesh
    return trimesh.Trimesh(nodes, faces, process=False).export(file_type=file_type)


def _values(payload):
    return {m["key"]: m["value"] for m in payload["metrics"]}


def _upload(client, path, name, data, **form):
    return client.post(path, files={"file": (name, data)}, data=form)


@pytest.mark.parametrize("file_type", ["obj", "ply", "off", "glb"])
def test_other_formats_give_the_same_results_as_stl(client, cube_mesh, file_type):
    stl = _upload(client, "/api/analyze", "cube.stl", _mesh_bytes(cube_mesh, "stl"), units="mm")
    other = _upload(client, "/api/analyze", f"cube.{file_type}",
                    _mesh_bytes(cube_mesh, file_type), units="mm")
    assert stl.status_code == 200 and other.status_code == 200, other.text
    assert other.json()["source_name"] == f"cube.{file_type}"
    expected, got = _values(stl.json()), _values(other.json())
    assert got.keys() == expected.keys()
    for key, value in expected.items():
        if value is None:  # unavailable in both (e.g. cavity results with cavities="fill")
            assert got[key] is None, key
        else:
            assert got[key] == pytest.approx(value, rel=1e-9, abs=1e-15), key
    assert got["volume"] == pytest.approx(1e-9)  # 1 mm^3 in m^3


@pytest.mark.parametrize("file_type", ["obj", "ply"])
def test_export_of_other_formats_matches_stl(client, cube_mesh, file_type):
    form = {"keys": "surface_area,volume,convexity"}
    stl = _upload(client, "/api/export", "cube.stl", _mesh_bytes(cube_mesh, "stl"), **form)
    other = _upload(client, "/api/export", f"cube.{file_type}", _mesh_bytes(cube_mesh, file_type), **form)
    assert other.status_code == 200, other.text
    metadata = {"source_file", "reader", "reader_version"}
    rows = lambda r: [row for row in csv.reader(io.StringIO(r.text)) if row[0] not in metadata]
    assert rows(other) == rows(stl)
    assert ["reader", "trimesh", ""] in csv.reader(io.StringIO(other.text))
    assert ["reader", "builtin-stl", ""] in csv.reader(io.StringIO(stl.text))


def test_uppercase_extension_is_accepted(client, cube_mesh):
    response = _upload(client, "/api/analyze", "CUBE.OBJ", _mesh_bytes(cube_mesh, "obj"))
    assert response.status_code == 200, response.text
    assert response.json()["source_name"] == "CUBE.OBJ"


def test_unsupported_extension_lists_the_accepted_ones(client):
    response = _upload(client, "/api/analyze", "particle.foo", b"1 2 3")
    assert response.status_code == 415
    for extension in web.WEB_EXTENSIONS:
        assert extension in response.json()["detail"]


def test_unreadable_file_is_a_client_error(client):
    pytest.importorskip("trimesh")
    response = _upload(client, "/api/analyze", "broken.ply", b"ply\nformat nonsense\n")
    assert response.status_code == 422
    assert response.json()["detail"]


def test_non_stl_without_trimesh_names_the_extra(client, cube_mesh, monkeypatch):
    data = _mesh_bytes(cube_mesh, "obj")
    monkeypatch.setattr(pyshape_io, "HAS_TRIMESH", False)
    response = _upload(client, "/api/analyze", "cube.obj", data)
    assert response.status_code == 503
    assert "trimesh" in response.json()["detail"]
    assert "pyshape[mesh]" in response.json()["detail"]
    stl = _upload(client, "/api/analyze", "cube.stl", _mesh_bytes(cube_mesh, "stl"))
    assert stl.status_code == 200  # STL still works with the built-in parser


def test_stl_reader_is_reported(client, cube_mesh):
    response = _upload(client, "/api/analyze", "cube.stl", _mesh_bytes(cube_mesh, "stl"))
    assert response.status_code == 200
    payload = response.json()
    assert payload["reader"] == "builtin-stl"
    assert payload["reader_version"] is None and payload["warnings"] == []


def test_stl_fallback_warning_in_api(client, cube_mesh, monkeypatch):
    trimesh = pytest.importorskip("trimesh")
    data = _mesh_bytes(cube_mesh, "stl")
    reason = "binary STL: the header gives 99 triangles"

    def reject(data):
        raise pyshape_io.STLParseError(reason)

    monkeypatch.setattr(pyshape_io, "_parse_stl", reject)  # simulate a file the parser rejects
    response = _upload(client, "/api/analyze", "cube.stl", data, include_csv="true")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["reader"] == "trimesh-fallback"
    assert payload["reader_version"] == trimesh.__version__
    assert len(payload["warnings"]) == 1 and reason in payload["warnings"][0]
    assert _values(payload)["volume"] == pytest.approx(1.0)
    rows = list(csv.reader(io.StringIO(payload["csv"])))
    assert ["reader", "trimesh-fallback", ""] in rows
    assert any(row[0] == "warning" and reason in row[1] for row in rows)
    export = _upload(client, "/api/export", "cube.stl", data)
    assert any(row[0] == "warning" for row in csv.reader(io.StringIO(export.text)))
    monkeypatch.setattr(pyshape_io, "HAS_TRIMESH", False)
    failed = _upload(client, "/api/analyze", "cube.stl", data)
    assert failed.status_code == 422 and reason in failed.json()["detail"]


def test_missing_format_package_is_named(client, monkeypatch):
    pytest.importorskip("trimesh")

    def needs_package(path):
        raise ImportError("missing `pip install pycollada`")

    monkeypatch.setattr(web, "load_geometry", needs_package)
    response = _upload(client, "/api/analyze", "cube.dae", b"<COLLADA/>")
    assert response.status_code == 503
    assert "pycollada" in response.json()["detail"]
    assert "trimesh, which is not installed" not in response.json()["detail"]


def _gltf(cube_mesh, uri):
    nodes, faces = cube_mesh
    blob = nodes.astype(np.float32).tobytes() + faces.astype(np.uint32).tobytes()
    uri = uri or "data:application/octet-stream;base64," + base64.b64encode(blob).decode()
    n_pos = len(nodes) * 12
    document = {
        "asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "buffers": [{"uri": uri, "byteLength": len(blob)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": n_pos},
                        {"buffer": 0, "byteOffset": n_pos, "byteLength": len(blob) - n_pos}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(nodes), "type": "VEC3",
             "min": nodes.min(axis=0).tolist(), "max": nodes.max(axis=0).tolist()},
            {"bufferView": 1, "componentType": 5125, "count": faces.size, "type": "SCALAR"},
        ],
    }
    return json.dumps(document).encode()


def test_web_accepts_library_formats_except_text_gltf_and_tetgen():
    # The library still reads both; each needs a second file next to it.
    assert {".gltf", ".ele"} <= set(pyshape_io.SUPPORTED_EXTENSIONS)
    assert web.WEB_EXTENSIONS == tuple(
        e for e in pyshape_io.SUPPORTED_EXTENSIONS if e not in (".gltf", ".ele"))


def test_tetrahedral_mesh_and_point_cloud_uploads(client):
    gmsh = "\n".join(["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$Nodes", "4", "1 0 0 0",
                      "2 1 0 0", "3 0 1 0", "4 0 0 1", "$EndNodes", "$Elements", "1",
                      "1 4 2 0 1 1 3 2 4", "$EndElements", ""])
    response = _upload(client, "/api/analyze", "tet.msh", gmsh.encode(), units="mm")
    assert response.status_code == 200, response.text
    assert response.json()["reader"] == "builtin-volume-mesh"
    assert _values(response.json())["volume"] == pytest.approx(1e-9 / 6)
    pytest.importorskip("scipy")
    points = "\n".join(["0 0 0", "1 0 0", "0 1 0", "0 0 1", "0.1 0.1 0.1", ""])
    response = _upload(client, "/api/analyze", "tet.xyz", points.encode(), units="mm")
    assert response.status_code == 200, response.text
    assert _values(response.json())["volume"] == pytest.approx(1e-9 / 6)
    assert "convex hull" in response.json()["warnings"][0]
    response = _upload(client, "/api/analyze", "tet.ele", b"1 4 0\n0 0 1 2 3\n")
    assert response.status_code == 415


@pytest.mark.parametrize("uri", [None, "cube.bin", "../secret.bin", "file:///etc/passwd",
                                 "http://127.0.0.1:9/x.bin"])
def test_gltf_is_not_accepted(client, cube_mesh, uri):
    for name in ("cube.gltf", "CUBE.GLTF"):
        response = _upload(client, "/api/analyze", name, _gltf(cube_mesh, uri))
        assert response.status_code == 415
        assert "Unsupported file type '.gltf'" in response.json()["detail"]


def test_glb_with_external_buffer_is_rejected(client):
    document = json.dumps({"asset": {"version": "2.0"},
                           "buffers": [{"uri": "outside.bin", "byteLength": 4}]}).encode()
    document += b" " * (-len(document) % 4)
    glb = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(document))
    glb += struct.pack("<II", len(document), 0x4E4F534A) + document
    response = _upload(client, "/api/analyze", "cube.glb", glb)
    assert response.status_code == 415


@pytest.mark.parametrize("data", [b"{not a glb}", b"glTF" + b"\x00" * 4])
def test_invalid_glb_is_a_client_error(client, data):
    response = _upload(client, "/api/analyze", "broken.glb", data)
    assert response.status_code == 422


def test_pages_accept_every_supported_extension():
    expected = list(web.WEB_EXTENSIONS)
    assert ".gltf" not in expected
    for page in ("index.html", "batch.html", "simplify.html"):
        accepts = re.findall(r'accept="([^"]+)"', (STATIC / page).read_text(encoding="utf-8"))
        assert accepts and all(a.split(",") == expected for a in accepts), page
        assert "STL file" not in (STATIC / page).read_text(encoding="utf-8")
    script = (STATIC / "batch.js").read_text(encoding="utf-8")
    listed = re.search(r"const EXTENSIONS = \[([^\]]+)\]", script).group(1)
    assert [e.strip().strip('"') for e in listed.split(",")] == expected
    assert "stl" not in script.lower().replace('".stl"', "")
    script = (STATIC / "simplify.js").read_text(encoding="utf-8")
    listed = re.search(r"const EXTENSIONS = \[([^\]]+)\]", script).group(1)
    assert [e.strip().strip('"') for e in listed.split(",")] == expected


def test_parallel_analysis_gives_the_same_results():
    from pathlib import Path

    from fastapi.testclient import TestClient

    from pyshape.web import app

    path = Path(__file__).parent.parent / "examples" / "assets" / "case-000001.stl"
    client = TestClient(app)
    answers = []
    for parallel in ("false", "true"):
        response = client.post("/api/analyze", data={"units": "mm", "parallel": parallel},
                               files={"file": (path.name, path.read_bytes())})
        assert response.status_code == 200, response.text
        answers.append(response.json()["metrics"])
    assert answers[0] == answers[1]


def test_parallel_simplification_gives_the_same_results():
    from pathlib import Path

    from fastapi.testclient import TestClient

    from pyshape.web import app

    path = Path(__file__).parent.parent / "examples" / "assets" / "case-000001.stl"
    client = TestClient(app)
    answers = []
    for parallel in ("false", "true"):
        response = client.post("/api/simplify", data={"target_faces": 500, "units": "mm",
                                                      "parallel": parallel},
                               files={"file": (path.name, path.read_bytes())})
        assert response.status_code == 200, response.text
        body = response.json()
        answers.append((body["faces_after"], body["comparison"]))
    assert answers[0] == answers[1]


def test_simplify_preview_of_the_original_shows_up_to_50000_faces():
    import numpy as np
    from fastapi.testclient import TestClient

    from pyshape.io import write_stl
    from pyshape.web import app

    rings, around = 100, 200  # a sphere of about 40 000 faces: above the usual 5000
    theta = np.linspace(0, np.pi, rings + 1)[1:-1]
    phi = np.linspace(0, 2 * np.pi, around, endpoint=False)
    nodes = [[0, 0, 1]] + [[np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)]
                            for t in theta for p in phi] + [[0, 0, -1]]
    faces = [[0, 1 + j, 1 + (j + 1) % around] for j in range(around)]
    for i in range(rings - 2):
        for j in range(around):
            a, b = 1 + i * around + j, 1 + i * around + (j + 1) % around
            faces += [[a, a + around, b], [b, a + around, b + around]]
    last = len(nodes) - 1
    base = 1 + (rings - 2) * around
    faces += [[last, base + (j + 1) % around, base + j] for j in range(around)]
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sphere.stl"
        write_stl(path, np.array(nodes), np.array(faces), name="sphere")
        data = path.read_bytes()
    response = TestClient(app).post(
        "/api/simplify", data={"target_faces": 2000, "include_preview": "true"},
        files={"file": ("sphere.stl", data)})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["faces_before"] > 39_000
    assert body["preview_original"]["shown_faces"] > 30_000
    assert body["preview_original"]["shown_faces"] <= 50_000


def test_simplify_preview_of_the_reduced_mesh_shows_up_to_10000_faces():
    import numpy as np
    from fastapi.testclient import TestClient

    from pyshape.io import write_stl
    from pyshape.web import app
    import tempfile
    from pathlib import Path

    rings, around = 100, 200
    theta = np.linspace(0, np.pi, rings + 1)[1:-1]
    phi = np.linspace(0, 2 * np.pi, around, endpoint=False)
    nodes = [[0, 0, 1]] + [[np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)]
                            for t in theta for p in phi] + [[0, 0, -1]]
    faces = [[0, 1 + j, 1 + (j + 1) % around] for j in range(around)]
    for i in range(rings - 2):
        for j in range(around):
            a, b = 1 + i * around + j, 1 + i * around + (j + 1) % around
            faces += [[a, a + around, b], [b, a + around, b + around]]
    last = len(nodes) - 1
    base = 1 + (rings - 2) * around
    faces += [[last, base + (j + 1) % around, base + j] for j in range(around)]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sphere.stl"
        write_stl(path, np.array(nodes), np.array(faces), name="sphere")
        data = path.read_bytes()
    client = TestClient(app)
    shown = {}
    for target in (8000, 20000):
        response = client.post("/api/simplify", data={"target_faces": target,
                                                      "include_preview": "true"},
                               files={"file": ("sphere.stl", data)})
        assert response.status_code == 200, response.text
        body = response.json()
        shown[target] = (body["faces_after"], body["preview_reduced"]["shown_faces"])
    assert shown[8000][1] == shown[8000][0]  # drawn in full
    assert shown[20000][0] > 10_000 and shown[20000][1] <= 10_000
