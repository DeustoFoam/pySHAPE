"""Scan page API (#1): upload slices, open, preview, segment, analyse, delete."""
import io
import os
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("skimage")
tifffile = pytest.importorskip("tifffile")

from fastapi.testclient import TestClient  # noqa: E402

from pyshape import web  # noqa: E402
from test_voxel import CLASSES, scan  # noqa: E402


def tiff_bytes(image):
    buffer = io.BytesIO()
    tifffile.imwrite(buffer, image)
    return buffer.getvalue()


@pytest.fixture
def client():
    with TestClient(web.create_app()) as client:
        yield client


def upload_slices(client, volume):
    job = client.post("/api/scan/jobs").json()["job_id"]
    for z in range(volume.shape[0]):
        response = client.post(f"/api/scan/jobs/{job}/files", data={"index": str(z)},
                               files={"file": (f"slice_{z}.tif", tiff_bytes(volume[z]))})
        assert response.status_code == 200, response.text
    return job


def upload_one_file(client, volume, name):
    """The whole volume as one multi-page TIFF or .npy file."""
    buffer = io.BytesIO()
    if name.endswith(".npy"):
        np.save(buffer, volume)
    else:
        tifffile.imwrite(buffer, volume)
    job = client.post("/api/scan/jobs").json()["job_id"]
    response = client.post(f"/api/scan/jobs/{job}/files", data={"index": "0"},
                           files={"file": (name, buffer.getvalue())})
    assert response.status_code == 200, response.text
    return job


def histogram_sample(volume):
    """The voxels /open counts: every second voxel of up to 16 evenly spaced slices."""
    nz = volume.shape[0]
    return volume[np.unique(np.linspace(0, nz - 1, min(16, nz)).astype(int)), ::2, ::2]


def check_histogram(histogram, volume):
    """The histogram spans the whole range of the sample; whole grey values get integer edges."""
    sample = histogram_sample(volume).astype(np.float64)
    edges, counts = np.array(histogram["edges"]), np.array(histogram["counts"])
    assert len(edges) == len(counts) + 1 and counts.sum() == sample.size
    assert edges[0] <= sample.min() < edges[1] and edges[-2] <= sample.max() <= edges[-1]
    if histogram["integer"]:
        assert np.all(edges == np.round(edges)) and len(set(np.diff(edges))) == 1
        assert sample.max() < edges[-1]  # the last bin holds edges[-2] ... edges[-1] - 1
    return edges, counts


def test_scan_workflow(client):
    volume = scan().astype(np.uint16)
    job = upload_slices(client, volume)
    info = client.post(f"/api/scan/jobs/{job}/open").json()
    assert info["shape"] == list(volume.shape) and info["kind"] == "scan"
    assert 100 < info["suggested_threshold"] < 600
    assert info["histogram"]["integer"]
    edges, counts = check_histogram(info["histogram"], volume)
    assert 256 <= len(counts) <= 512 and edges[1] - edges[0] == 4  # ~2000 grey values
    assert edges[-1] > 1900  # the bright inclusion, beyond the 99.9 percentile
    assert info["window"][0] < 120 and info["window"][1] < 1000  # percentiles, as before

    for _ in range(200):  # Y and X sections wait for the reduced copy read in the background
        response = client.get(f"/api/scan/jobs/{job}/section", params={"axis": "y", "index": 30})
        if response.status_code != 202:
            break
        assert "Preparing the vertical sections" in response.json()["detail"]
        time.sleep(0.05)
    assert response.headers["X-Index"] == "30" and response.headers["X-Step"] == "1"
    h, w = int(response.headers["X-Height"]), int(response.headers["X-Width"])
    section = np.frombuffer(response.content, dtype="<f4").reshape(h, w)
    np.testing.assert_array_equal(section, volume[:, 30, :])
    assert client.get(f"/api/scan/jobs/{job}/labels-section").status_code == 409
    assert client.post(f"/api/scan/jobs/{job}/meshes", json={"voxel_size": [1, 1, 1]}).status_code == 409

    request = {"classes": [{"name": c.name, "low": c.low, "high": min(c.high, 1e300),
                            "role": c.role} for c in CLASSES],
               "crop": {"x": [0, 100]}, "voxel_size": [0.01, 0.01, 0.01], "h": 2,
               "min_voxels": 50}
    segmented = client.post(f"/api/scan/jobs/{job}/segment", json=request).json()
    assert segmented["grains"] == 3 and segmented["crop"][2] == [0, 100]
    parallel = segmented["settings"]["parallel"]  # one process by default
    assert parallel["processes"] == 1 and parallel["text"] == "1 process, one block"
    labels = client.get(f"/api/scan/jobs/{job}/labels-section", params={"axis": "z", "index": 40})
    grains = np.frombuffer(labels.content, dtype="<u4").reshape(90, 110)
    assert len(np.unique(grains)) == 4 and not grains[:, 100:].any()

    exported = client.post(f"/api/scan/jobs/{job}/meshes",
                           json={"voxel_size": [10, 10, 10], "units": "um", "min_voxels": 50,
                                 "source": "folder sand: 80 TIFF slices"}).json()
    text = exported["settings_text"]
    for line in ("  source: folder sand: 80 TIFF slices", "  region: z 0:80 y 0:90 x 0:100",
                 "  voxel size (dx, dy, dz): 10 10 10 um", "  class light: 200 ... 450 (particle)",
                 "  class oxide: 801 ... max (ignore)", "  watershed h (voxels): 2",
                 "  dropped ignored: 1", "  meshes written: 3"):
        assert line in text.splitlines(), line
    names = [g["stl"] for g in exported["grains"] if g["stl"]]
    assert len(names) == 3 and sorted(g["class"] for g in exported["grains"]) == ["heavy", "light", "light"]
    assert int.from_bytes(client.get(f"/api/scan/jobs/{job}/stl/{names[0]}").content[80:84], "little") > 100

    result = client.post(f"/api/scan/jobs/{job}/analyze",
                         json={"voxel_size": [10, 10, 10], "units": "um", "output_units": "mm"}).json()
    analysed = [g for g in result["grains"] if g["result"]]
    assert sorted(g["class"] for g in analysed) == ["heavy", "light", "light"]
    assert analysed[0]["csv"].splitlines()[1] == "source_file,scan region z0:80 y0:90 x0:100,"
    assert result["summary_csv"].splitlines()[0].startswith("source_file,label,class,")
    assert "  principal dimensions: pca" in result["settings_text"].splitlines()
    assert ("  form classes (Zingg diagram): angelidakis: Angelidakis et al. (2022)"
            in result["settings_text"])
    assert result["summary_csv"].splitlines()[0].count("form_class [angelidakis]") == 1
    zingg = client.post(f"/api/scan/jobs/{job}/analyze",
                        json={"voxel_size": [10, 10, 10], "classification": "zingg"}).json()
    assert "form classes (Zingg diagram): zingg: Zingg (1935)" in zingg["settings_text"]
    assert all(g["result"]["form_classification"] == "zingg" for g in zingg["grains"] if g["result"])
    assert client.post(f"/api/scan/jobs/{job}/analyze",
                       json={"voxel_size": [10, 10, 10], "classification": "x"}).status_code == 422
    assert client.get(f"/api/scan/jobs/{job}/progress").json()["stage"] == ""

    folder = client.app.state.scan_jobs.jobs[job].folder
    assert client.delete(f"/api/scan/jobs/{job}").status_code == 200
    assert not folder.exists()
    assert client.get(f"/api/scan/jobs/{job}/progress").status_code == 404


SCALES = {  # grey value = a * scan() + b, in the range of each data type
    "uint8": (0.2, 20),        # background 40, grains 80 and 140, wall 54, noise 3
    "uint16": (20.0, 0.0),
    "int16": (10.0, -5000.0),  # signed: background -4000, grains -2000 and 1000
    "float32": (0.001, 0.0),   # e.g. attenuation coefficients
}


@pytest.mark.parametrize("dtype, layout, smooth", [
    ("uint8", "slices", 0.0), ("uint8", "slices", 1.0), ("uint8", "stack.npy", 0.0),
    ("uint16", "stack.tif", 0.0), ("int16", "stack.npy", 0.0), ("float32", "stack.tif", 0.0),
], ids=["uint8-slices", "uint8-smooth-slices", "uint8-npy", "uint16-tiff", "int16-npy",
        "float32-tiff"])
def test_scan_of_each_data_type(client, dtype, layout, smooth):
    from scipy import ndimage

    a, b = SCALES[dtype]
    grey = a * scan() + b
    if smooth:  # smoothed noise: neighbouring 8-bit voxels are often equal
        grey = ndimage.gaussian_filter(grey, smooth)
    if np.dtype(dtype).kind in "iu":
        limits = np.iinfo(dtype)
        grey = np.clip(np.round(grey), limits.min, limits.max)
    volume = grey.astype(dtype)
    job = upload_slices(client, volume) if layout == "slices" else upload_one_file(client, volume, layout)
    info = client.post(f"/api/scan/jobs/{job}/open").json()
    assert info["kind"] == "scan" and info["dtype"] == dtype
    assert info["format"] == {"slices": "tiff-slices", "stack.tif": "tiff", "stack.npy": "npy"}[layout]
    assert info["histogram"]["integer"] == (dtype != "float32")
    edges, counts = check_histogram(info["histogram"], volume)
    if dtype == "uint8":  # one bin per grey value, up to the inclusion (clipped at 255)
        assert np.all(np.diff(edges) == 1) and (smooth or edges[-1] == 256)
    level = lambda value: a * value + b  # noqa: E731 - grey level of scan() value
    assert level(100) < info["suggested_threshold"] < level(600)  # background < t < heavy
    assert info["window"][0] < level(300) < info["window"][1]

    response = client.get(f"/api/scan/jobs/{job}/section", params={"axis": "z", "index": 40})
    section = np.frombuffer(response.content, dtype="<f4").reshape(90, 110)
    np.testing.assert_array_equal(section, volume[40].astype(np.float32))

    classes = [{"name": c.name, "low": a * c.low + b, "high": min(a * c.high + b, 1e300),
                "role": c.role} for c in CLASSES]
    segmented = client.post(f"/api/scan/jobs/{job}/segment", json={  # smoothed once only
        "classes": classes, "voxel_size": [1, 1, 1], "smooth_sigma": 0 if smooth else 1,
        "h": 2, "min_voxels": 50}).json()
    assert segmented["grains"] == 3, segmented
    result = client.post(f"/api/scan/jobs/{job}/analyze",
                         json={"voxel_size": [10, 10, 10], "units": "um", "stl": True}).json()
    analysed = [g for g in result["grains"] if g["result"]]
    assert sorted(g["class"] for g in analysed) == ["heavy", "light", "light"]
    assert all(g["stl"] for g in analysed)
    exported = client.post(f"/api/scan/jobs/{job}/meshes",
                           json={"voxel_size": [10, 10, 10], "units": "um"}).json()
    assert sum(1 for g in exported["grains"] if g["stl"]) == 3


def test_histogram_skips_values_that_are_not_numbers(client):
    volume = (0.001 * scan()).astype(np.float32)
    volume[:, :5, :5] = np.nan  # outside the field of view of some reconstructions
    job = upload_one_file(client, volume, "scan.npy")
    info = client.post(f"/api/scan/jobs/{job}/open").json()
    assert info["kind"] == "scan" and not info["histogram"]["integer"]
    edges = np.array(info["histogram"]["edges"])
    assert np.all(np.isfinite(edges)) and len(edges) == 513
    assert np.isfinite(info["suggested_threshold"]) and np.all(np.isfinite(info["window"]))


def test_labelled_image_in_one_file(client):
    labels = np.zeros((20, 30, 30), dtype=np.uint16)
    labels[5:15, 5:15, 5:15] = 3
    labels[5:15, 18:28, 10:20] = 9
    job = client.post("/api/scan/jobs").json()["job_id"]
    buffer = io.BytesIO()
    np.save(buffer, labels)
    client.post(f"/api/scan/jobs/{job}/files", data={"index": "0"},
                files={"file": ("labels.npy", buffer.getvalue())})
    assert client.post(f"/api/scan/jobs/{job}/open").json()["kind"] == "labels"
    assert client.post(f"/api/scan/jobs/{job}/segment",
                       json={"voxel_size": [1, 1, 1]}).json()["grains"] == 2
    result = client.post(f"/api/scan/jobs/{job}/analyze", json={"voxel_size": [2, 2, 2]}).json()
    assert [g["label"] for g in result["grains"]] == [3, 9]
    assert result["grains"][0]["result"]["metrics"]
    assert result["grains"][0]["stl"] is None
    assert client.get(f"/api/scan/jobs/{job}/stl/grain_0003.stl").status_code == 404

    result = client.post(f"/api/scan/jobs/{job}/analyze",
                         json={"voxel_size": [2, 2, 2], "stl": True}).json()
    assert [g["stl"] for g in result["grains"]] == ["grain_0003.stl", "grain_0009.stl"]
    mesh = client.get(f"/api/scan/jobs/{job}/stl/grain_0003.stl")
    assert mesh.status_code == 200 and mesh.headers["content-type"] == "model/stl"
    from pyshape.io import load_stl
    path = client.app.state.scan_jobs.jobs[job].folder / "check.stl"
    path.write_bytes(mesh.content)
    nodes, _ = load_stl(path)
    assert np.allclose(nodes.max(axis=0) - nodes.min(axis=0), 20, atol=2)  # 10 voxels of 2
    for bad in ("..%2Fserver.lock", "grain_3.csv", "check.stl"):
        assert client.get(f"/api/scan/jobs/{job}/stl/{bad}").status_code == 404
    client.post(f"/api/scan/jobs/{job}/analyze", json={"voxel_size": [2, 2, 2]})
    assert client.get(f"/api/scan/jobs/{job}/stl/grain_0003.stl").status_code == 404


def test_scan_job_errors(client):
    assert client.get("/api/scan/jobs/../progress").status_code == 404
    assert client.get("/api/scan/jobs/" + "0" * 32 + "/progress").status_code == 404
    job = client.post("/api/scan/jobs").json()["job_id"]
    bad = client.post(f"/api/scan/jobs/{job}/files", data={"index": "0"},
                      files={"file": ("x.png", b"123")})
    assert bad.status_code == 415
    assert client.post(f"/api/scan/jobs/{job}/open").status_code == 422
    assert client.get(f"/api/scan/jobs/{job}/section").status_code == 409
    for _ in range(3):
        client.post("/api/scan/jobs")
    # At most 4 jobs: a fifth replaces the job idle for longest (a page that never deleted it).
    assert client.post("/api/scan/jobs").status_code == 200
    assert client.get(f"/api/scan/jobs/{job}/progress").status_code == 404
    assert len(client.app.state.scan_jobs.jobs) == 4


def test_stale_job_folders_are_removed(tmp_path):
    from pyshape.web_scan import LOCK_NAME, ScanJobs, remove_stale_roots

    stale = tmp_path / "pyshape-scan-old"
    (stale / "job").mkdir(parents=True)
    (stale / LOCK_NAME).write_bytes(b"\0")             # lock file nobody holds: killed server
    unlocked_old = tmp_path / "pyshape-scan-ancient"   # no lock file, older than an hour
    unlocked_old.mkdir()
    os.utime(unlocked_old, (time.time() - 7200, time.time() - 7200))
    recent = tmp_path / "pyshape-scan-recent"          # no lock file, recent: kept
    recent.mkdir()
    jobs = ScanJobs()
    assert jobs.root is None                            # nothing created before the first job
    jobs.create()                                       # in the real temporary folder
    try:
        held = jobs.root
        removed = remove_stale_roots(tmp_path)
        assert sorted(p.name for p in removed) == ["pyshape-scan-ancient", "pyshape-scan-old"]
        assert recent.exists()
        assert held not in remove_stale_roots(held.parent)  # a running server's folder stays
        assert held.exists()
    finally:
        jobs.close()
    assert not held.exists()


def test_segmentation_in_blocks_with_labels_on_disk(client):
    volume = scan().astype(np.uint16)
    job = upload_slices(client, volume)
    client.post(f"/api/scan/jobs/{job}/open")
    request = {"classes": [{"name": c.name, "low": c.low, "high": min(c.high, 1e300),
                            "role": c.role} for c in CLASSES],
               "voxel_size": [1, 1, 1], "h": 2, "min_voxels": 50, "memory_gb": 0.02}
    segmented = client.post(f"/api/scan/jobs/{job}/segment", json=request).json()
    assert segmented["grains"] == 3 and segmented["settings"]["blocks"]["count"] > 1
    state = client.app.state.scan_jobs.jobs[job]
    first = Path(state.labels.filename)
    assert isinstance(state.labels, np.memmap) and first.exists()
    analysed = client.post(f"/api/scan/jobs/{job}/analyze", json={"voxel_size": [1, 1, 1]}).json()
    assert sum(1 for g in analysed["grains"] if g["result"]) == 3
    # A new segmentation replaces the label file; a stopped one leaves no labels.
    request["memory_gb"] = None
    assert client.post(f"/api/scan/jobs/{job}/segment", json=request).json()["grains"] == 3
    assert not first.exists()
    state.stop.set()
    original = state.stop.clear
    state.stop.clear = lambda: None  # keep the stop request set when the run starts
    request["memory_gb"] = 0.02
    stopped = client.post(f"/api/scan/jobs/{job}/segment", json=request)
    state.stop.clear = original
    assert stopped.status_code == 409 and state.labels is None
    assert client.post(f"/api/scan/jobs/{job}/stop").json() == {"stopping": True}


def test_labelled_image_copied_to_disk_in_slabs(client, monkeypatch):
    from pyshape import web_scan

    monkeypatch.setattr(web_scan, "LABEL_SLAB_VOXELS", 30 * 30 * 3)  # 3 slices at a time
    labels = np.zeros((20, 30, 30), dtype=np.uint16)
    labels[2:9, 5:15, 5:15] = 3
    labels[8:18, 18:28, 10:20] = 9
    job = client.post("/api/scan/jobs").json()["job_id"]
    for z in range(labels.shape[0]):
        client.post(f"/api/scan/jobs/{job}/files", data={"index": str(z)},
                    files={"file": (f"l{z}.tif", tiff_bytes(labels[z]))})
    assert client.post(f"/api/scan/jobs/{job}/open").json()["kind"] == "labels"
    assert client.post(f"/api/scan/jobs/{job}/segment",
                       json={"voxel_size": [1, 1, 1]}).json()["grains"] == 2
    state = client.app.state.scan_jobs.jobs[job]
    assert isinstance(state.labels, np.memmap)
    np.testing.assert_array_equal(state.labels, labels)


def _sphericities(result):
    return [{m["key"]: m["value"] for m in g["result"]["metrics"]}["sphericity_wadell"]
            for g in result["grains"] if g["result"]]


def test_meshing_options_of_the_scan_page(client):
    volume = scan().astype(np.uint16)
    job = upload_one_file(client, volume, "scan.npy")
    client.post(f"/api/scan/jobs/{job}/open")
    request = {"classes": [{"name": c.name, "low": c.low, "high": min(c.high, 1e300),
                            "role": c.role} for c in CLASSES],
               "voxel_size": [1, 1, 1], "h": 2, "min_voxels": 50}
    assert client.post(f"/api/scan/jobs/{job}/segment", json=request).json()["grains"] == 3
    mask = client.post(f"/api/scan/jobs/{job}/analyze", json={"voxel_size": [1, 1, 1]}).json()
    grey = client.post(f"/api/scan/jobs/{job}/analyze",
                       json={"voxel_size": [1, 1, 1], "meshing": "grey", "smoothing": 5}).json()
    for by_mask, by_grey in zip(_sphericities(mask), _sphericities(grey)):
        assert by_grey > by_mask + 0.03
    lines = grey["settings_text"].splitlines()
    assert any(line.startswith("  method: marching cubes (Lewiner) of the grey values")
               for line in lines)
    assert "  smoothing of the mesh: Taubin, 5 passes" in lines
    assert client.post(f"/api/scan/jobs/{job}/analyze",
                       json={"voxel_size": [1, 1, 1], "meshing": "x"}).status_code == 422
    # The export of the meshes uses the meshing of the analysis.
    exported = client.post(f"/api/scan/jobs/{job}/meshes",
                           json={"voxel_size": [1, 1, 1], "meshing": "grey"}).json()
    assert sum(1 for g in exported["grains"] if g["stl"]) == 3
    lines = exported["settings_text"].splitlines()
    assert any(line.startswith("  method: marching cubes (Lewiner) of the grey values")
               for line in lines)
    assert "  smoothing: none (STL files are written as meshed)" in lines


def test_grey_meshing_needs_a_greyscale_scan(client):
    labels = np.zeros((20, 30, 30), dtype=np.uint16)
    labels[5:15, 5:15, 5:15] = 3
    job = upload_one_file(client, labels, "labels.npy")
    client.post(f"/api/scan/jobs/{job}/open")
    client.post(f"/api/scan/jobs/{job}/segment", json={"voxel_size": [1, 1, 1]})
    response = client.post(f"/api/scan/jobs/{job}/analyze",
                           json={"voxel_size": [1, 1, 1], "meshing": "grey"})
    assert response.status_code == 422 and "greyscale scan" in response.json()["detail"]
    response = client.post(f"/api/scan/jobs/{job}/meshes",
                           json={"voxel_size": [1, 1, 1], "meshing": "grey"})
    assert response.status_code == 422 and "greyscale scan" in response.json()["detail"]
    blurred = client.post(f"/api/scan/jobs/{job}/analyze",
                          json={"voxel_size": [1, 1, 1], "meshing": "blur"}).json()
    assert "blurred by a Gaussian" in blurred["settings_text"]
