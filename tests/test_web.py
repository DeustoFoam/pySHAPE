import importlib.util
import csv
import numpy as np
import io
import sys

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("python_multipart")
from fastapi.testclient import TestClient

from pyshape import analyze_file
from pyshape import web


@pytest.fixture
def client():
    with TestClient(web.create_app()) as client:
        yield client


def test_static_app_and_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert "Analyse the particle" in client.get("/").text
    for name in ["app.js", "style.css", "pyshape-icon.svg", "pyshape-logo.svg"]:
        response = client.get(f"/static/{name}")
        assert response.status_code == 200
        assert response.text
    assert 'rel="icon"' in client.get("/").text
    assert client.get("/docs").status_code == 200
    assert "/api/analyze" in client.get("/openapi.json").json()["paths"]


def test_api_matches_library(client, stl_path):
    response = client.post(
        "/api/analyze",
        files={"file": (stl_path.name, stl_path.read_bytes())},
        data={"units": "mm"},
    )
    assert response.status_code == 200
    assert response.json() == analyze_file(stl_path, units="mm").to_dict()
    assert "preview" not in response.json()


def test_preview_is_bounded(client, stl_path, monkeypatch):
    monkeypatch.setattr(web, "MAX_PREVIEW_FACES", 2)
    response = client.post(
        "/api/analyze",
        files={"file": ("../../particle.stl", stl_path.read_bytes())},
        data={"include_preview": "true"},
    )
    result = response.json()
    assert result["source_name"] == "particle.stl"
    assert result["preview"]["shown_faces"] == 2
    assert result["preview"]["total_faces"] == 4
    assert len(result["preview"]["triangles"]) == 2
    assert len(result["preview"]["triangles"][0]) == 3
    assert next(m["value"] for m in result["metrics"] if m["key"] == "n_faces") == 4


def test_csv_matches_library(client, stl_path):
    response = client.post(
        "/api/export",
        files={"file": (stl_path.name, stl_path.read_bytes())},
        data={"keys": "surface_area,volume"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    expected = analyze_file(stl_path).to_csv(["surface_area", "volume"])
    assert list(csv.reader(io.StringIO(response.text))) == list(csv.reader(io.StringIO(expected)))


@pytest.mark.parametrize("path", ["/api/analyze", "/api/export"])
@pytest.mark.parametrize("filename,data,code", [
    ("bad.foo", b"not a mesh", 415),
    ("noextension", b"not a mesh", 415),
    ("empty.stl", b"", 422),
    ("empty.obj", b"", 422),
    ("bad.stl", b"not STL", 422),
])
def test_invalid_uploads(client, path, filename, data, code):
    response = client.post(path, files={"file": (filename, data)})
    assert response.status_code == code
    assert response.json()["detail"]


def test_invalid_units_and_selection(client, stl_path):
    files = {"file": (stl_path.name, stl_path.read_bytes())}
    assert client.post("/api/analyze", files=files, data={"units": "invalid"}).status_code == 422
    response = client.post("/api/export", files=files, data={"keys": "invalid"})
    assert response.status_code == 422
    assert "Unknown metric" in response.json()["detail"]
    assert client.post("/api/analyze").status_code == 422


def test_upload_limit(client, stl_path, monkeypatch):
    monkeypatch.setattr(web, "MAX_UPLOAD_BYTES", 16)
    response = client.post("/api/analyze", files={"file": ("mesh.stl", stl_path.read_bytes())})
    assert response.status_code == 413


def test_open_surface_has_explicit_errors(client):
    triangle = b"solid t\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendsolid t\n"
    response = client.post("/api/analyze", files={"file": ("open.stl", triangle)})
    assert response.status_code == 200
    volume = next(m for m in response.json()["metrics"] if m["key"] == "volume")
    assert volume["value"] is None
    assert "closed" in volume["error"]


def test_multisolid_api_and_preview_use_union(client, cube_mesh, monkeypatch):
    pytest.importorskip("manifold3d")
    import numpy as np
    import trimesh

    nodes, faces = cube_mesh
    mesh = trimesh.Trimesh(
        vertices=np.vstack((nodes, nodes + [0.5, 0, 0])),
        faces=np.vstack((faces, faces[:, ::-1] + len(nodes))),
        process=False,
    )
    files = {"file": ("multisolid.stl", mesh.export(file_type="stl"))}
    response = client.post("/api/analyze", files=files, data={"include_preview": "true"})
    assert response.status_code == 200
    payload = response.json()
    values = {m["key"]: m["value"] for m in payload["metrics"]}
    assert values["volume"] == pytest.approx(1.5, rel=1e-6)
    assert values["surface_area"] == pytest.approx(8, rel=1e-6)
    assert payload["preview"]["total_faces"] == values["n_faces"]
    exported = client.post("/api/export", files=files, data={"keys": "volume,surface_area"})
    assert exported.status_code == 200
    rows = {row[0]: row[1] for row in csv.reader(io.StringIO(exported.text))}
    assert float(rows["volume"]) == pytest.approx(1.5, rel=1e-6)
    assert float(rows["surface_area"]) == pytest.approx(8, rel=1e-6)
    monkeypatch.setitem(sys.modules, "manifold3d", None)
    for endpoint in ("/api/analyze", "/api/export"):
        unavailable = client.post(endpoint, files=files)
        assert unavailable.status_code == 503
        assert "pyshape-particles[mesh]" in unavailable.json()["detail"]


def test_api_axes_method(client, stl_path):
    response = client.post(
        "/api/analyze",
        files={"file": (stl_path.name, stl_path.read_bytes())},
        data={"axes": "min_volume"},
    )
    assert response.status_code == 200
    assert response.json() == analyze_file(stl_path, axes="min_volume").to_dict()
    assert response.json()["axes_method"] == "min_volume"
    bad = client.post(
        "/api/analyze",
        files={"file": (stl_path.name, stl_path.read_bytes())},
        data={"axes": "feret"},
    )
    assert bad.status_code == 422
    assert "Unknown axes method" in bad.json()["detail"]


def test_large_preview_is_simplified_not_sampled(client, tmp_path, monkeypatch):
    trimesh = pytest.importorskip("trimesh")
    mesh = trimesh.creation.icosphere(subdivisions=4)  # 5120 faces
    path = tmp_path / "sphere.stl"
    mesh.export(path)
    monkeypatch.setattr(web, "MAX_PREVIEW_FACES", 1000)
    result = client.post(
        "/api/analyze",
        files={"file": (path.name, path.read_bytes())},
        data={"include_preview": "true"},
    ).json()
    preview = result["preview"]
    assert preview["total_faces"] == 5120
    assert 0 < preview["shown_faces"] <= 1000
    # Simplified (most of the budget used), not a sparse subset of faces.
    assert preview["shown_faces"] > 500
    corners = np.asarray(preview["triangles"]).reshape(-1, 3)
    assert np.abs(np.linalg.norm(corners, axis=1)).max() <= 0.51


def test_output_units_form_field(client, stl_path):
    files = lambda: {"file": (stl_path.name, stl_path.read_bytes())}
    default = client.post("/api/analyze", files=files(), data={"units": "mm"}).json()
    assert default["output_units"] == "m"
    assert default == analyze_file(stl_path, units="mm").to_dict()
    in_mm = client.post("/api/analyze", files=files(), data={"units": "mm", "output_units": "mm"}).json()
    assert in_mm == analyze_file(stl_path, units="mm", output_units="mm").to_dict()
    exported = client.post(
        "/api/export", files=files(),
        data={"units": "mm", "output_units": "mm", "keys": "surface_area"},
    )
    assert exported.text.splitlines()[-1].endswith(",mm^2")
    bad = client.post("/api/analyze", files=files(), data={"units": "mm", "output_units": "km"})
    assert bad.status_code == 422


def test_auto_units_rejected_by_api(client, stl_path):
    files = {"file": (stl_path.name, stl_path.read_bytes())}
    response = client.post("/api/analyze", files=files, data={"units": "auto"})
    assert response.status_code == 422
    assert "Unknown units 'auto'" in response.json()["detail"]


def test_batch_page_and_navigation(client):
    page = client.get("/batch")
    assert page.status_code == 200
    assert "Analyse all" in page.text and "webkitdirectory" in page.text
    assert client.get("/static/batch.js").status_code == 200
    for path in ("/", "/batch"):
        html = client.get(path).text
        assert 'href="/batch"' in html and 'href="/"' in html


def test_pages_share_the_results_layout(client):
    # Every page: a Results heading with the download button, then Table and Zingg tabs.
    for path, download in (("/", 'id="download"'), ("/batch", 'id="download-all"'),
                           ("/scan", 'id="download-all"')):
        html = client.get(path).text
        assert 'class="results-heading"' in html and ">Results</h2>" in html
        heading = html.index('class="results-heading"')
        assert heading < html.index(download) < html.index('id="result-tabs"')
        for element in ('id="result-tab-table"', 'id="result-panel-table"',
                        'id="result-tab-zingg"', 'id="result-panel-zingg"', 'id="result-zingg"'):
            assert element in html, (path, element)
    for path in ("/batch", "/scan"):
        assert 'id="result-tab-histogram"' in client.get(path).text


def test_analyze_can_include_csv(client, stl_path):
    files = lambda: {"file": (stl_path.name, stl_path.read_bytes())}
    payload = client.post("/api/analyze", files=files(), data={"units": "mm", "include_csv": "true"}).json()
    expected = analyze_file(stl_path, units="mm")
    assert payload["csv"] == expected.to_csv()
    assert "csv" not in client.post("/api/analyze", files=files()).json()
    picked = client.post("/api/analyze", files=files(), data={"include_csv": "true", "keys": "volume"}).json()
    assert picked["csv"] == analyze_file(stl_path).to_csv(["volume"])
    bad = client.post("/api/analyze", files=files(), data={"include_csv": "true", "keys": "invalid"})
    assert bad.status_code == 422


def test_api_documentation_is_complete(client, stl_path):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["description"]
    result = analyze_file(stl_path)
    for metric in result.metrics:  # every metric key is documented
        assert f"`{metric.key}`" in schema["info"]["description"]
    bodies = schema["components"]["schemas"]
    for name in ("Body_analyze_api_analyze_post", "Body_export_api_export_post"):
        fields = bodies[name]["properties"]
        assert all(field.get("description") for field in fields.values())
        assert fields["units"]["enum"] == ["as-is", "um", "mm", "cm", "m", "inch"]
        assert fields["axes"]["enum"] == ["pca", "min_volume", "min_surface_area", "min_sum_edges",
                                          "aabb", "inertia_ellipsoid", "fitted_ellipsoid",
                                          "geometric_ellipsoid"]
        assert fields["output_units"]["enum"][0] == "same"
    analyze = schema["paths"]["/api/analyze"]["post"]
    export = schema["paths"]["/api/export"]["post"]
    for operation in (analyze, export):
        assert operation["summary"] and operation["description"]
        assert {"200", "413", "415", "422", "503"} <= set(operation["responses"])
    assert list(export["responses"]["200"]["content"]) == ["text/csv"]
    response_schema = analyze["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema["$ref"].endswith("/AnalysisResponse")
    documented = set(bodies["AnalysisResponse"]["properties"])
    assert set(result.to_dict()) | {"preview", "csv"} == documented
    assert set(bodies["MetricRecord"]["properties"]) == set(result.to_dict()["metrics"][0])


def test_api_groups_match_library(client, stl_path):
    response = client.post("/api/analyze", files={"file": (stl_path.name, stl_path.read_bytes())})
    api_groups = [metric["group"] for metric in response.json()["metrics"]]
    library = [metric.group for metric in analyze_file(stl_path).metrics]
    assert api_groups == library

def test_descriptors_endpoint(client):
    from pyshape import descriptors

    response = client.get("/api/descriptors")
    assert response.status_code == 200
    assert response.json() == descriptors.as_dict()
    schema = client.get("/openapi.json").json()
    assert "/api/descriptors" in schema["paths"]
    assert "/api/descriptors" in schema["info"]["description"]
    # The metric table in /docs shows the short help of each key.
    assert descriptors.METRICS["orientation_C"]["short"] in schema["info"]["description"]
    assert client.get("/static/help.js").status_code == 200
    for page in ["/", "/batch"]:
        assert "/static/help.js" in client.get(page).text
    assert "dataset.metric = metric.key" in client.get("/static/app.js").text


def test_classification_reaches_results_and_csv(client, stl_path):
    from pyshape.form import FORM_CLASSIFICATIONS

    files = {"file": (stl_path.name, stl_path.read_bytes())}
    for classification in FORM_CLASSIFICATIONS:
        result = client.post("/api/analyze", files=files,
                             data={"classification": classification}).json()
        expected = analyze_file(stl_path, classification=classification)
        assert result["form_classification"] == classification
        assert result["form_class"] == expected.form_class
        text = client.post("/api/export", files=files,
                           data={"classification": classification}).text
        assert f"form_classification,{classification}," in text
    assert client.post("/api/analyze", files=files,
                       data={"classification": "sneed"}).status_code == 422
    schema = client.get("/openapi.json").json()
    assert "angelidakis" in str(schema)


def test_pages_offer_the_form_classes_and_chart_controls():
    """The pages wire charts.js (#38): Form classes setting sent to the server, cumulative
    curve, scheme choice, PNG buttons, and the Zingg panel of the Single particle page."""
    import re
    from pathlib import Path

    from pyshape.form import FORM_CLASSIFICATIONS

    static = Path(web.__file__).with_name("static")
    page = {name: (static / name).read_text(encoding="utf-8")
            for name in ("index.html", "batch.html", "scan.html", "app.js", "batch.js", "scan.js")}
    for name in ("index.html", "batch.html", "scan.html"):
        options = re.search(r'<select id="classification">(.*?)</select>', page[name], re.S).group(1)
        assert re.findall(r'value="([a-z]+)"', options) == list(FORM_CLASSIFICATIONS), name
    for name in ("app.js", "batch.js", "scan.js"):
        assert re.search(r'classification[:"]', page[name]), name
    assert 'data.append("classification"' in page["app.js"] and "particleZingg(" in page["app.js"]
    assert "/static/charts.js" in page["index.html"] and 'id="result-zingg"' in page["index.html"]
    for name in ("batch.html", "scan.html"):
        for element in ('id="result-cumulative"', 'id="result-cumulative-readout"',
                        'id="result-weight"', 'id="result-classification"'):
            assert element in page[name], (name, element)
        assert sorted(re.findall(r'data-save="([a-z-]+)"', page[name])) == [
            "result-cumulative", "result-histogram", "result-zingg"], name
    # batch.js writes the settings file in the browser, as pyshape.batch does
    listed = dict(re.findall(r'^  (\w+): "([^"]+)",$', page["batch.js"], re.M))
    assert {k: listed[k] for k in FORM_CLASSIFICATIONS} == FORM_CLASSIFICATIONS


def test_scan_page_names_the_missing_packages(client, monkeypatch):
    monkeypatch.setitem(sys.modules, "tifffile", None)  # import tifffile now fails
    response = client.post("/api/scan/jobs")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "tifffile" in detail and sys.executable in detail and "-m pip install" in detail
    assert ("scikit-image" in detail) == (importlib.util.find_spec("skimage") is None)


def test_smoothing_on_the_single_particle_and_batch_pages(client, tmp_path):
    """The pages send ``smoothing``: the mesh is smoothed before the analysis and the preview."""
    pytest.importorskip("skimage")
    from pyshape.io import write_stl
    from pyshape.voxel import mesh_label

    z, y, x = np.indices((30, 30, 30)) + 0.5
    nodes, faces = mesh_label((z - 15.3) ** 2 + (y - 15.1) ** 2 + (x - 14.6) ** 2 <= 100, 1.0)
    path = tmp_path / "ball.stl"
    write_stl(path, nodes, faces)
    files = lambda: {"file": (path.name, path.read_bytes())}  # noqa: E731
    plain = client.post("/api/analyze", files=files(), data={"include_preview": "true"}).json()
    smooth = client.post("/api/analyze", files=files(),
                         data={"smoothing": "20", "include_preview": "true"}).json()
    value = lambda payload, key: next(m["value"] for m in payload["metrics"] if m["key"] == key)  # noqa: E731
    assert plain["smoothing"] == 0 and smooth["smoothing"] == 20
    assert value(smooth, "surface_area") < 0.95 * value(plain, "surface_area")
    assert smooth["preview"]["triangles"] != plain["preview"]["triangles"]
    exported = client.post("/api/export", files=files(), data={"smoothing": "20"}).text
    assert "smoothing,\"Taubin, 20 passes\"" in exported or "smoothing,Taubin, 20 passes" in exported
    for bad in ("-1", "1001", "x"):
        assert client.post("/api/analyze", files=files(), data={"smoothing": bad}).status_code == 422


def test_decimate_on_the_single_particle_and_batch_pages(client, tmp_path):
    """The pages send ``decimate`` (an advanced option): reduced, recorded, previewed."""
    from pyshape.io import write_stl

    from test_simplify import _bumpy

    nodes, faces = _bumpy(4)  # 5120 faces
    path = tmp_path / "dense.stl"
    write_stl(path, nodes, faces)
    files = lambda: {"file": (path.name, path.read_bytes())}  # noqa: E731
    value = lambda payload, key: next(m["value"] for m in payload["metrics"] if m["key"] == key)  # noqa: E731
    plain = client.post("/api/analyze", files=files(), data={"include_preview": "true"}).json()
    reduced = client.post("/api/analyze", files=files(),
                          data={"decimate": "600", "include_preview": "true"}).json()
    assert plain["decimated_from"] == 0 and reduced["decimated_from"] == 5120
    assert reduced["decimation_kept"] == ["volume", "centroid", "inertia"]
    assert value(reduced, "n_faces") <= 600
    assert value(reduced, "volume") == pytest.approx(value(plain, "volume"), rel=1e-9)
    assert reduced["preview"]["total_faces"] == value(reduced, "n_faces")
    assert any(w.startswith("the mesh was reduced") for w in reduced["warnings"])
    exported = client.post("/api/export", files=files(), data={"decimate": "600"}).text
    assert "decimation," in exported
    for bad in ("-1", "3", "x"):
        assert client.post("/api/analyze", files=files(), data={"decimate": bad}).status_code == 422
    for page in ("/", "/batch"):
        html = client.get(page).text
        more = html.index('<details class="more">')
        assert more < html.index('id="mesh-decimate"') < html.index("</details>", more)


def test_pages_show_the_package_version():
    import pyshape
    from fastapi.testclient import TestClient
    from pyshape.web import create_app
    client = TestClient(create_app())
    for url in ("/", "/batch", "/scan", "/simplify"):
        html = client.get(url).text
        assert f"v{pyshape.__version__}" in html and "{{version}}" not in html


@pytest.mark.parametrize("path", ["/", "/batch", "/scan", "/simplify"])
def test_pages_link_the_documentation_of_this_version(client, path):
    from pyshape import __version__
    from pyshape.web import docs_url
    major, minor = __version__.split(".")[:2]
    assert docs_url() == f"https://deustofoam.github.io/pySHAPE/{major}.{minor}/"
    assert docs_url("bad") == "https://deustofoam.github.io/pySHAPE/"
    page = client.get(path).text
    assert f'href="{docs_url()}"' in page and ">Documentation</a>" in page
    assert "{{" not in page                                  # every placeholder replaced
    assert 'href="/docs"' in page                            # the HTTP API, in the title menu


def test_point_cloud_preview_has_the_points(client):
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "examples" / "assets" / "synthetic" / "point_cloud_sphere.xyz"
    with path.open("rb") as stream:
        body = client.post("/api/analyze", files={"file": (path.name, stream.read())},
                           data={"include_preview": "true"}).json()
    points = np.asarray(body["preview"]["points"])
    assert points.shape == (2000, 3)
    assert np.abs(points).max() <= 0.5 + 1e-9  # same unit-size frame as the triangles
    mesh = client.post("/api/analyze", files={"file": ("a.stl", (path.parent / "sphere.stl").read_bytes())},
                       data={"include_preview": "true"}).json()
    assert mesh["preview"]["points"] == []
