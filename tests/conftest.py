from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def tetra_mesh():
    nodes = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    faces = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]], dtype=int)
    return nodes, faces


@pytest.fixture
def stl_path():
    return Path(__file__).resolve().parents[1] / "examples" / "assets" / "Tetrahedron_ascii.stl"


@pytest.fixture
def cube_mesh():
    nodes = np.array([
        [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
        [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1],
    ], dtype=float)
    faces = np.array([
        [0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
    ])
    return nodes, faces


@pytest.fixture(autouse=True)
def _scan_work_dir(tmp_path_factory, monkeypatch):
    """The Scan page's job folders go to a temporary folder, analysed in one process."""
    monkeypatch.setenv("PYSHAPE_WORK_DIR", str(tmp_path_factory.getbasetemp() / "scan-work"))
    try:
        from pyshape import web_scan
    except ImportError:  # the web extra is not installed
        return
    monkeypatch.setattr(web_scan, "ANALYSIS_WORKERS", 1)
