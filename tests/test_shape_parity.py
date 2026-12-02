"""Features of SHAPE added in 0.2.2: axis-aligned box, minimal surface-area and
edge-sum boxes, minimal bounding sphere, convex hull analysed as a particle."""
from pathlib import Path

import numpy as np
import pytest

from pyshape import (
    aabb_box, analyze_file, analyze_mesh, convex_hull_mesh, load_geometry, min_bounding_sphere,
    min_sum_edges_box, min_surface_area_box, min_volume_box, pca_box,
)
from pyshape.batch import main as batch_main

SYNTHETIC = Path(__file__).resolve().parents[1] / "examples" / "assets" / "synthetic"


def rotation(seed):
    q, r = np.linalg.qr(np.random.default_rng(seed).normal(size=(3, 3)))
    q *= np.sign(np.diag(r))
    return q if np.linalg.det(q) > 0 else -q


def cuboid(a=4.0, b=2.0, c=1.0):
    return np.array([[x, y, z] for x in (0, a) for y in (0, b) for z in (0, c)], float)


def mesh(name):
    geometry = load_geometry(SYNTHETIC / f"{name}.stl")
    return geometry.nodes, geometry.faces


# --- axis-aligned box ---------------------------------------------------------

def test_aabb_is_the_extent_along_the_axes_and_depends_on_orientation():
    points = cuboid() + [10.0, -3.0, 2.0]
    box = aabb_box(points)
    assert (box.short, box.intermediate, box.long) == (1.0, 2.0, 4.0)
    np.testing.assert_allclose(box.center, [12.0, -2.0, 2.5])
    np.testing.assert_allclose(np.abs(box.directions), np.eye(3)[[2, 1, 0]])
    turned = aabb_box(points @ rotation(1).T)
    assert turned.volume > box.volume * 1.2  # not a property of the particle


# --- minimal boxes ------------------------------------------------------------

@pytest.mark.parametrize("function", [min_volume_box, min_surface_area_box, min_sum_edges_box])
def test_minimal_boxes_of_a_cuboid_are_the_cuboid(function):
    pytest.importorskip("scipy")
    box = function(cuboid() @ rotation(2).T)
    np.testing.assert_allclose([box.short, box.intermediate, box.long], [1, 2, 4], rtol=1e-9)


def test_each_minimal_box_is_smallest_in_its_own_measure():
    pytest.importorskip("scipy")
    points = np.random.default_rng(3).normal(size=(60, 3)) * [3.0, 1.5, 1.0]
    boxes = {"volume": min_volume_box(points), "surface_area": min_surface_area_box(points),
             "sum_edges": min_sum_edges_box(points), "pca": pca_box(points),
             "aabb": aabb_box(points)}
    for measure in ("volume", "surface_area", "sum_edges"):
        best = getattr(boxes[measure], measure)
        for other in boxes.values():
            assert best <= getattr(other, measure) * (1 + 1e-9), measure
    for box in boxes.values():  # every box contains every point
        projected = (points - box.center) @ box.directions.T
        half = np.array([box.short, box.intermediate, box.long]) / 2
        assert np.all(np.abs(projected) <= half + 1e-9)


@pytest.mark.parametrize("function", [min_surface_area_box, min_sum_edges_box])
def test_minimal_boxes_do_not_depend_on_orientation(function):
    pytest.importorskip("scipy")
    points = np.random.default_rng(4).normal(size=(40, 3)) * [2.0, 1.2, 1.0]
    reference = function(points)
    for seed in (5, 6):
        turned = function(points @ rotation(seed).T + 7.0)
        np.testing.assert_allclose(
            [turned.short, turned.intermediate, turned.long],
            [reference.short, reference.intermediate, reference.long], rtol=1e-6)


def test_minimal_surface_area_box_beats_a_dense_angle_search():
    """For the axis of the result, no rotation of the cross-section does better."""
    pytest.importorskip("scipy")
    points = np.random.default_rng(7).normal(size=(50, 3)) * [3.0, 1.0, 0.8]
    box = min_surface_area_box(points)
    for k in range(3):
        axis = box.directions[k]
        others = box.directions[[i for i in range(3) if i != k]]
        h = np.ptp(points @ axis)
        planar = points @ others.T
        theta = np.linspace(0, np.pi / 2, 4001)
        x = np.cos(theta)[:, None] * planar[:, 0] + np.sin(theta)[:, None] * planar[:, 1]
        y = np.cos(theta)[:, None] * planar[:, 1] - np.sin(theta)[:, None] * planar[:, 0]
        a, b = np.ptp(x, axis=1), np.ptp(y, axis=1)
        assert box.surface_area <= (2 * (a * b + h * (a + b))).min() * (1 + 1e-9)


@pytest.mark.parametrize("axes", ["aabb", "min_surface_area", "min_sum_edges"])
def test_new_axes_methods_in_the_analysis(axes):
    if axes != "aabb":
        pytest.importorskip("scipy")
    values = analyze_file(SYNTHETIC / "cuboid_4_2_1.stl", axes=axes).values
    assert (values["axis_S"], values["axis_I"], values["axis_L"]) == pytest.approx((1, 2, 4))
    assert values["zingg_SI"] == pytest.approx(0.5)


# --- minimal bounding sphere --------------------------------------------------

def test_bounding_sphere_of_a_cuboid_and_of_a_sphere():
    sphere = min_bounding_sphere(cuboid() + 5.0)
    np.testing.assert_allclose(sphere.center, [7.0, 6.0, 5.5])
    assert sphere.radius == pytest.approx(np.sqrt(21) / 2)
    nodes, _ = mesh("sphere")
    assert min_bounding_sphere(nodes).diameter == pytest.approx(
        2 * np.linalg.norm(nodes, axis=1).max())


@pytest.mark.parametrize("seed", range(5))
def test_bounding_sphere_is_minimal(seed):
    """Every point inside, and the centre lies in the convex hull of the touching points
    (the optimality condition of the smallest enclosing ball)."""
    rng = np.random.default_rng(seed)
    points = rng.normal(size=(200, 3)) * rng.uniform(0.5, 3.0, 3)
    sphere = min_bounding_sphere(points)
    distances = np.linalg.norm(points - sphere.center, axis=1)
    assert distances.max() <= sphere.radius * (1 + 1e-12)
    support = points[distances >= sphere.radius * (1 - 1e-9)]
    assert 2 <= len(support) <= 4
    # centre = convex combination of the support points (non-negative weights summing to 1)
    system = np.vstack([support.T, np.ones(len(support))])
    weights = np.linalg.lstsq(system, np.append(sphere.center, 1.0), rcond=None)[0]
    np.testing.assert_allclose(system @ weights, np.append(sphere.center, 1.0), atol=1e-9)
    assert weights.min() >= -1e-9


def test_bounding_sphere_without_scipy(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_scipy(name, *args, **kwargs):
        if name.startswith("scipy"):
            raise ModuleNotFoundError("No module named 'scipy'", name="scipy")
        return real_import(name, *args, **kwargs)

    points = np.random.default_rng(9).normal(size=(100, 3))
    expected = min_bounding_sphere(points)
    monkeypatch.setattr(builtins, "__import__", no_scipy)
    assert min_bounding_sphere(points).radius == pytest.approx(expected.radius, rel=1e-12)


def test_bounding_sphere_diameter_result():
    result = analyze_file(SYNTHETIC / "cuboid_4_2_1.stl", units="mm", output_units="mm")
    metric = next(m for m in result.metrics if m.key == "bounding_sphere_diameter")
    assert metric.value == pytest.approx(np.sqrt(21))
    assert metric.unit == "mm" and metric.group == "Size and mass properties"
    open_values = analyze_file(SYNTHETIC / "open_ellipsoid.stl").values
    assert open_values["bounding_sphere_diameter"] is not None  # vertices only


# --- convex hull --------------------------------------------------------------

def test_convex_hull_mesh_is_closed_and_outward():
    pytest.importorskip("scipy")
    nodes, faces = mesh("torus_3_1")
    hull_nodes, hull_faces = convex_hull_mesh(nodes)
    values = analyze_mesh(hull_nodes, hull_faces).values
    assert values["convexity"] == pytest.approx(1.0)
    tri = hull_nodes[hull_faces]
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    assert signed == pytest.approx(values["volume"])  # already oriented outwards


def test_convex_hull_analysis():
    pytest.importorskip("scipy")
    particle = analyze_file(SYNTHETIC / "torus_3_1.stl")
    hull = analyze_file(SYNTHETIC / "torus_3_1.stl", convex_hull=True)
    assert hull.convex_hull and not particle.convex_hull
    assert hull.values["convexity"] == pytest.approx(1.0)
    assert hull.values["volume"] == pytest.approx(particle.values["volume"]
                                                  / particle.values["convexity"])
    assert hull.values["bounding_sphere_diameter"] == pytest.approx(
        particle.values["bounding_sphere_diameter"])
    assert hull.to_csv().splitlines()[1:3] == ["source_file,torus_3_1.stl,",
                                               "analysed,convex_hull,"]
    # A convex particle is its own hull.
    box = analyze_file(SYNTHETIC / "cuboid_4_2_1.stl", convex_hull=True).values
    reference = analyze_file(SYNTHETIC / "cuboid_4_2_1.stl").values
    for key in ("volume", "surface_area", "inertia_I1", "sphericity_wadell"):
        assert box[key] == pytest.approx(reference[key])


def test_convex_hull_of_open_meshes_and_cavities():
    pytest.importorskip("scipy")
    open_hull = analyze_file(SYNTHETIC / "open_ellipsoid.stl", convex_hull=True)
    assert open_hull.values["volume"] is not None and not open_hull.warnings
    kept = analyze_file(SYNTHETIC / "sphere_with_two_cavities.stl", cavities="keep",
                        convex_hull=True).values
    assert kept["n_cavities"] == 0 and kept["porosity"] == 0


def test_batch_convex_hull_option(tmp_path):
    pytest.importorskip("scipy")
    (tmp_path / "torus.stl").write_bytes((SYNTHETIC / "torus_3_1.stl").read_bytes())
    assert batch_main([str(tmp_path), "--convex-hull", "--keys", "convexity", "--csv", "particles"]) == 0
    assert "analysed,convex_hull," in (tmp_path / "torus.csv").read_text(encoding="utf-8")


def test_web_convex_hull_and_new_axes():
    pytest.importorskip("scipy")
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from pyshape import web

    with TestClient(web.create_app()) as client:
        files = {"file": ("torus.stl", (SYNTHETIC / "torus_3_1.stl").read_bytes())}
        body = client.post("/api/analyze", files=files,
                           data={"convex_hull": "true", "axes": "min_sum_edges",
                                 "include_preview": "true"}).json()
        assert body["convex_hull"] is True and body["axes_method"] == "min_sum_edges"
        values = {m["key"]: m["value"] for m in body["metrics"]}
        assert values["convexity"] == pytest.approx(1.0)
        assert body["preview"]["total_faces"] < 2000  # the hull, not the torus
        csv = client.post("/api/export", files=files, data={"convex_hull": "true"}).text
        assert "analysed,convex_hull," in csv
