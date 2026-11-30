"""Scan page API (#1): upload slices, open, preview, segment, analyse, delete."""
import io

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

    response = client.get(f"/api/scan/jobs/{job}/section", params={"axis": "y", "index": 30})
    h, w = int(response.headers["X-Height"]), int(response.headers["X-Width"])
    section = np.frombuffer(response.content, dtype="<f4").reshape(h, w)
    np.testing.assert_array_equal(section, volume[:, 30, :])
    assert client.get(f"/api/scan/jobs/{job}/labels-section").status_code == 409

    request = {"classes": [{"name": c.name, "low": c.low, "high": min(c.high, 1e300),
                            "role": c.role} for c in CLASSES],
               "crop": {"x": [0, 100]}, "voxel_size": [0.01, 0.01, 0.01], "h": 2,
               "min_voxels": 50}
    segmented = client.post(f"/api/scan/jobs/{job}/segment", json=request).json()
    assert segmented["grains"] == 3 and segmented["crop"][2] == [0, 100]
    labels = client.get(f"/api/scan/jobs/{job}/labels-section", params={"axis": "z", "index": 40})
    grains = np.frombuffer(labels.content, dtype="<u4").reshape(90, 110)
    assert len(np.unique(grains)) == 4 and not grains[:, 100:].any()

    result = client.post(f"/api/scan/jobs/{job}/analyze",
                         json={"voxel_size": [10, 10, 10], "units": "um", "output_units": "mm"}).json()
    analysed = [g for g in result["grains"] if g["result"]]
    assert sorted(g["class"] for g in analysed) == ["heavy", "light", "light"]
    assert analysed[0]["csv"].splitlines()[1] == "source_file,scan region z0:80 y0:90 x0:100,"
    assert result["summary_csv"].splitlines()[0].startswith("source_file,label,class,")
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
    assert client.post("/api/scan/jobs").status_code == 429  # at most 4 jobs
