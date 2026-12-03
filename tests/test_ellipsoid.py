"""Principal dimensions from the inertia-equivalent and the fitted ellipsoids (#6)."""
import numpy as np
import pytest

from pyshape import analyze_mesh
from pyshape.bounding import AXES_METHODS
from pyshape.ellipsoid import (
    ELLIPSOID_METHODS, fit_ellipsoid, fit_ellipsoid_geometric, fitted_ellipsoid,
    geometric_ellipsoid, inertia_ellipsoid, surface_samples, vertex_areas,
)

# The geometric fit samples the surface in cells aligned with its principal
# directions, so results agree to about 1e-5 (not to rounding) across rotations.
SAMPLED = {"geometric_ellipsoid": 1e-4}


def icosphere(subdivisions):
    t = (1 + 5 ** 0.5) / 2
    verts = [np.array(v, float) / np.linalg.norm(v) for v in (
        (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
        (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1))]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
             (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
             (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    nodes, faces = subdivide(np.array(verts), np.array(faces), subdivisions, project=True)
    return nodes, faces


def subdivide(nodes, faces, levels, project=False):
    """Midpoint subdivision; ``project`` puts new vertices on the unit sphere."""
    verts = [np.asarray(v, float) for v in nodes]
    faces = [tuple(f) for f in faces]
    for _ in range(levels):
        cache, new = {}, []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cache:
                m = (verts[a] + verts[b]) / 2
                verts.append(m / np.linalg.norm(m) if project else m)
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            new += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = new
    return np.array(verts), np.array(faces)


def rotation(a, b, c):
    rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    rz = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return rz @ ry @ rx


CUBE = (np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], float),
        np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                  [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]]))
TETRA = (np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]], float),
         np.array([[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]]))


def test_methods_are_registered():
    assert set(ELLIPSOID_METHODS) <= set(AXES_METHODS)
    assert AXES_METHODS[:2] == ("pca", "min_volume")  # defaults and order unchanged


def test_analytic_ellipsoid_recovered_and_converges():
    radii = np.array([3.0, 2.0, 1.0])
    move = rotation(0.3, 1.0, -0.4), np.array([5.0, 1.0, -2.0])
    errors = []
    for level in (2, 3, 4):
        sphere, faces = icosphere(level)
        nodes = (sphere * radii) @ move[0].T + move[1]
        fitted = fitted_ellipsoid(nodes, faces)
        # Vertices lie exactly on the ellipsoid: the fit is exact.
        assert np.allclose([fitted.a, fitted.b, fitted.c], radii, rtol=1e-10)
        assert np.allclose(fitted.center, move[1], atol=1e-10)
        inertia = inertia_ellipsoid(nodes, faces)
        errors.append(np.abs(np.array([inertia.a, inertia.b, inertia.c]) / radii - 1).max())
        assert np.allclose(inertia.center, move[1], atol=1e-10)
        # The long axis lies along the rotated x axis.
        assert abs(abs(inertia.directions[2] @ move[0][:, 0]) - 1) < 1e-6
    assert errors[-1] < 1e-3
    # Second-order convergence: each refinement divides the error by about 4.
    assert errors[0] / errors[1] > 3.5 and errors[1] / errors[2] > 3.5


@pytest.mark.parametrize("method", ELLIPSOID_METHODS)
def test_sphere_has_equal_dimensions(method):
    nodes, faces = icosphere(3)
    values = analyze_mesh(nodes * 2.5, faces, axes=method).values
    rel = SAMPLED.get(method, 1e-12)
    assert values["axis_S"] == pytest.approx(values["axis_L"], rel=rel)
    assert values["axis_I"] == pytest.approx(values["axis_L"], rel=rel)
    assert values["zingg_SI"] == pytest.approx(1.0, rel=rel)
    assert values["zingg_IL"] == pytest.approx(1.0, rel=rel)


@pytest.mark.parametrize("mesh", [CUBE, TETRA], ids=["cube", "tetrahedron"])
def test_platonic_solids_have_equal_dimensions_without_scatter(mesh):
    nodes, faces = mesh
    rng = np.random.default_rng(3)
    for method, (n, f) in (("inertia_ellipsoid", (nodes, faces)),
                           ("fitted_ellipsoid", subdivide(nodes, faces, 3)),
                           ("geometric_ellipsoid", (nodes, faces))):
        lengths = []
        for _ in range(5):
            q, _ = np.linalg.qr(rng.standard_normal((3, 3)))
            values = analyze_mesh(n @ q.T + rng.normal(size=3), f, axes=method).values
            lengths.append([values["axis_S"], values["axis_I"], values["axis_L"]])
        lengths = np.array(lengths)
        # No scatter over rotations (unlike the PCA box).
        scatter = SAMPLED.get(method, 1e-9)
        assert np.ptp(lengths, axis=0).max() < scatter * lengths.max(), method
        # Equal lengths: exact for the inertia ellipsoid (isotropic inertia); for the
        # algebraic fit, up to the asymmetry of the triangulation of the subdivided
        # surface; for the geometric fit, up to its sampling.
        tolerance = {"inertia_ellipsoid": 1e-9, "fitted_ellipsoid": 1e-2}.get(method, 1e-4)
        assert np.ptp(lengths[0]) < tolerance * lengths.max(), method


def test_cuboid_inertia_ellipsoid_has_box_ratios():
    nodes, faces = CUBE
    nodes = nodes * [4.0, 2.0, 1.0]
    values = analyze_mesh(nodes, faces, axes="inertia_ellipsoid").values
    factor = np.sqrt(5 / 3)
    assert [values["axis_S"], values["axis_I"], values["axis_L"]] == pytest.approx(
        [factor * 1, factor * 2, factor * 4], rel=1e-12)
    assert values["zingg_SI"] == pytest.approx(0.5) and values["zingg_IL"] == pytest.approx(0.5)


@pytest.mark.parametrize("method", ELLIPSOID_METHODS)
def test_rotation_and_translation_invariance(method):
    sphere, faces = icosphere(3)
    x, y, z = sphere.T
    nodes = sphere * (1 + 0.15 * np.sin(3 * x) * np.cos(2 * y) + 0.1 * z ** 3)[:, None] * [1.5, 1, 0.7]
    base = analyze_mesh(nodes, faces, axes=method).values
    moved = analyze_mesh(nodes @ rotation(0.7, -0.2, 2.1).T + [10, -3, 4], faces, axes=method).values
    for key in ("axis_S", "axis_I", "axis_L", "sphericity_krumbein", "zingg_SI", "zingg_IL"):
        assert moved[key] == pytest.approx(base[key], rel=SAMPLED.get(method, 1e-9)), key


def test_fit_is_area_weighted_by_default():
    sphere, faces = icosphere(3)
    nodes = sphere * [3.0, 2.0, 1.0]
    weights = vertex_areas(nodes, faces)
    assert weights.sum() == pytest.approx(
        0.5 * np.linalg.norm(np.cross(nodes[faces[:, 1]] - nodes[faces[:, 0]],
                                      nodes[faces[:, 2]] - nodes[faces[:, 0]]), axis=1).sum())
    # On exact ellipsoid points, weighted and unweighted (SHAPE) fits agree.
    unweighted = fitted_ellipsoid(nodes, faces, weighting="none")
    assert [unweighted.a, unweighted.b, unweighted.c] == pytest.approx([3, 2, 1], rel=1e-10)
    with pytest.raises(ValueError, match="weighting"):
        fitted_ellipsoid(nodes, faces, weighting="volume")


def test_degenerate_fits_are_reported():
    with pytest.raises(ValueError, match="at least nine points"):
        fit_ellipsoid(CUBE[0])
    plane = np.column_stack([np.random.default_rng(0).uniform(size=(50, 2)), np.zeros(50)])
    with pytest.raises(ValueError, match="do not determine a quadric"):
        fit_ellipsoid(plane)
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 24, endpoint=False), np.linspace(-1, 1, 9))
    hyperboloid = np.column_stack([(np.cosh(v) * np.cos(u)).ravel(),
                                   (np.cosh(v) * np.sin(u)).ravel(), np.sinh(v).ravel()])
    with pytest.raises(ValueError, match="not an ellipsoid"):
        fit_ellipsoid(hyperboloid)


def test_unavailable_dimensions_are_explicit_errors():
    # Too few vertices to fit; open surface without volume for the inertia ellipsoid.
    fitted = analyze_mesh(*CUBE, axes="fitted_ellipsoid")
    errors = {m.key: m.error for m in fitted.metrics}
    for key in ("axis_S", "axis_L", "sphericity_krumbein", "zingg_SI", "angelidakis_flatness"):
        assert fitted.values[key] is None and errors[key].startswith("ellipsoid fit failed"), key
    assert fitted.values["volume"] == pytest.approx(1.0)  # other results are unaffected
    open_surface = analyze_mesh([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], axes="inertia_ellipsoid")
    error = {m.key: m.error for m in open_surface.metrics}["axis_S"]
    assert open_surface.values["axis_S"] is None and "inertia-equivalent ellipsoid" in error


@pytest.mark.parametrize("method, source", [
    ("inertia_ellipsoid", "inertia-equivalent ellipsoid"), ("fitted_ellipsoid", "fitted ellipsoid"),
    ("geometric_ellipsoid", "geometric ellipsoid fit")])
def test_groups_and_labels_name_the_method(method, source):
    nodes, faces = icosphere(2)
    result = analyze_mesh(nodes * [2, 1.5, 1], faces, axes=method)
    groups = {m.key: m.group for m in result.metrics}
    assert groups["axis_S"] == f"Principal dimensions ({source})"
    assert groups["zingg_SI"] == f"Form from S, I, L ({source})"
    assert result.axes_method == method


def test_geometric_fit_recovers_an_analytic_ellipsoid():
    radii = np.array([3.0, 2.0, 1.0])
    move = rotation(0.3, 1.0, -0.4), np.array([5.0, 1.0, -2.0])
    errors = []
    for level in (2, 3, 4):
        sphere, faces = icosphere(level)
        fit = geometric_ellipsoid((sphere * radii) @ move[0].T + move[1], faces)
        errors.append(np.abs(np.array([fit.a, fit.b, fit.c]) / radii - 1).max())
        assert np.allclose(fit.center, move[1], atol=1e-3)
        assert abs(abs(fit.directions[2] @ move[0][:, 0]) - 1) < 1e-6  # long axis along x
    # The facets lie inside the ellipsoid: the error shrinks as the mesh is refined.
    assert errors[-1] < 1e-3 and errors[0] > errors[1] > errors[2]
    # On points exactly on an ellipsoid, the fit is exact.
    sphere, _ = icosphere(3)
    fit = fit_ellipsoid_geometric((sphere * radii) @ move[0].T + move[1])
    assert [fit.a, fit.b, fit.c] == pytest.approx(radii, rel=1e-6)


@pytest.mark.parametrize("box", [[4, 2, 1], [10, 1, 1], [20, 2, 1]])
def test_geometric_fit_does_not_depend_on_the_meshing(box):
    """A box of 8 vertices and its subdivisions give the same ellipsoid, unlike the
    algebraic fit (which needs nine vertices and then changes with the meshing)."""
    nodes, faces = CUBE
    nodes = nodes * box
    fits = [geometric_ellipsoid(*subdivide(nodes, faces, level)) for level in (0, 1, 3)]
    axes = np.array([[f.a, f.b, f.c] for f in fits])
    assert np.ptp(axes, axis=0).max() < 1e-3 * axes.max()
    assert np.all(axes[0] < np.array(box))  # inside the box, an ellipsoid of the same proportions
    assert axes[0, 2] / axes[0, 1] == pytest.approx(box[2] / box[1], abs=0.05)
    algebraic = [fitted_ellipsoid(*subdivide(nodes, faces, level)).a for level in (1, 3)]
    assert abs(algebraic[0] - algebraic[1]) > 0.1 * algebraic[1]


def test_surface_samples_cover_the_surface():
    nodes, faces = CUBE
    nodes = nodes * [4.0, 2.0, 1.0]
    points, weights = surface_samples(nodes, faces)
    assert weights.sum() == pytest.approx(2 * (8 + 4 + 2))  # the surface area
    assert len(points) > 1000  # each large triangle is split
    assert np.all((points >= nodes.min(axis=0) - 1e-12) & (points <= nodes.max(axis=0) + 1e-12))
    assert surface_samples(nodes[:3], [[0, 1, 2], [0, 0, 1]])[0].shape == (len(
        surface_samples(nodes[:3], [[0, 1, 2]])[0]), 3)  # zero-area triangles left out


def test_geometric_fit_errors():
    with pytest.raises(ValueError, match="at least nine points"):
        fit_ellipsoid_geometric(CUBE[0])
    plane = np.column_stack([np.random.default_rng(0).uniform(size=(50, 2)), np.zeros(50)])
    with pytest.raises(ValueError, match="coplanar"):
        fit_ellipsoid_geometric(plane)
    with pytest.raises(ValueError, match="weights"):
        fit_ellipsoid_geometric(plane, -np.ones(50))
    # A flat open surface: S, I, L unavailable, explained.
    square = analyze_mesh([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], [[0, 1, 2], [0, 2, 3]],
                          axes="geometric_ellipsoid")
    error = {m.key: m.error for m in square.metrics}["axis_S"]
    assert square.values["axis_S"] is None and error.startswith("ellipsoid fit failed")


def test_geometric_fit_of_a_cuboid_with_eight_vertices():
    # The algebraic fit cannot fit 8 vertices; the geometric fit samples the faces.
    values = analyze_mesh(*CUBE, axes="geometric_ellipsoid").values
    assert values["axis_S"] == pytest.approx(values["axis_L"], rel=1e-4)
    assert 0.5 < values["axis_S"] < np.sqrt(3)


def _cylinder(sections, radius=1.0, height=10.0):
    """A closed cylinder: two rings of ``sections`` vertices and the centres of the caps."""
    angle = 2 * np.pi * np.arange(sections) / sections
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle), np.zeros(sections)])
    nodes = np.vstack([ring, ring + [0, 0, height], [[0, 0, 0], [0, 0, height]]])
    k = np.arange(sections)
    j = (k + 1) % sections
    bottom, top = 2 * sections, 2 * sections + 1
    faces = np.vstack([np.column_stack([k, j, k + sections]),
                       np.column_stack([j, j + sections, k + sections]),
                       np.column_stack([np.full(sections, bottom), j, k]),
                       np.column_stack([np.full(sections, top), k + sections, j + sections])])
    return nodes, faces


def test_degenerate_algebraic_fit_is_reported():
    """A coarse cylinder (vertices on two circles) fits a quadric that is an ellipsoid
    only by rounding, with semi-axes of ~1e7: reported as unavailable, not as S/I ~ 0."""
    nodes, faces = _cylinder(16)
    with pytest.raises(ValueError, match="degenerate"):
        fitted_ellipsoid(nodes, faces)
    result = analyze_mesh(nodes, faces, axes="fitted_ellipsoid")
    error = {m.key: m.error for m in result.metrics}["zingg_SI"]
    assert result.values["zingg_SI"] is None and "degenerate" in error
    # The geometric fit samples the faces and fits it.
    assert analyze_mesh(nodes, faces, axes="geometric_ellipsoid").values["zingg_IL"] < 0.3
    # Elongated fits that are exaggerated but not degenerate are unchanged (a = 8 x reach).
    long_box = subdivide(CUBE[0] * [20, 2, 1], CUBE[1], 3)
    assert fitted_ellipsoid(*long_box).a == pytest.approx(33.02, rel=1e-3)
