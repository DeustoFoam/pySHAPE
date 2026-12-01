"""Scan page API (#1): upload slices, open, preview, segment, analyse, delete."""
import io
import os
import time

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


def test_scan_workflow(client):
    volume = scan().astype(np.uint16)
    job = upload_slices(client, volume)
    info = client.post(f"/api/scan/jobs/{job}/open").json()
    assert info["shape"] == list(volume.shape) and info["kind"] == "scan"
    assert 100 < info["suggested_threshold"] < 600
    assert len(info["histogram"]["counts"]) == 256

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
    assert client.get(f"/api/scan/jobs/{job}/progress").json()["stage"] == ""

    folder = client.app.state.scan_jobs.jobs[job].folder
    assert client.delete(f"/api/scan/jobs/{job}").status_code == 200
    assert not folder.exists()
    assert client.get(f"/api/scan/jobs/{job}/progress").status_code == 404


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
