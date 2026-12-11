"""Mesh reduction by quadric edge collapse (issue #48)."""
import numpy as np
import pytest

from pyshape import analyze_mesh, simplify_mesh
from pyshape.simplify import match_properties, mesh_moments
from pyshape.analysis import check_decimate


def _ellipsoid(subdivisions=4, axes=(3.0, 2.0, 1.0)):
    """Closed, consistently oriented geodesic ellipsoid (icosahedron subdivided)."""
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t],
                  [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float)
    f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9],
                  [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2],
                  [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10],
                  [8, 6, 7], [9, 8, 1]])
    for _ in range(subdivisions):
        edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        unique, inverse = np.unique(edges, axis=0, return_inverse=True)
        mid = (v[unique[:, 0]] + v[unique[:, 1]]) / 2
        ids = len(v) + inverse.reshape(3, -1).T
        v = np.vstack([v, mid])
        a, b, c = f.T
        ab, bc, ca = ids.T
        f = np.concatenate([np.stack([a, ab, ca], 1), np.stack([b, bc, ab], 1),
                            np.stack([c, ca, bc], 1), np.stack([ab, bc, ca], 1)])
    v = v / np.linalg.norm(v, axis=1)[:, None] * np.asarray(axes)
    return v, f


def _bumpy(subdivisions=4):
    """A rough, non-ellipsoidal closed particle: an ellipsoid with bumps."""
    v, f = _ellipsoid(subdivisions)
    u = v / np.array([3.0, 2.0, 1.0])
    bumps = 1 + 0.08 * np.sin(5 * u[:, 0]) * np.cos(4 * u[:, 1]) + 0.05 * np.sin(7 * u[:, 2])
    return v * bumps[:, None], f


def _relative_errors(nodes, faces, reference):
    volume0, centroid0, second0 = reference
    volume, centroid, second = mesh_moments(nodes, faces)
    size = volume0 ** (1 / 3)
    return (abs(volume / volume0 - 1), np.abs(centroid - centroid0).max() / size,
            np.abs(second - second0).max() / np.abs(second0).max())


def _check_closed_and_oriented(faces):
    directed = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    # Every directed edge once, and its reverse once: closed, manifold, oriented.
    assert len(np.unique(directed, axis=0)) == len(directed)
    reverse = {tuple(e) for e in directed[:, ::-1]}
    assert all(tuple(e) in reverse for e in directed)


def test_reduces_to_the_target_and_keeps_a_closed_oriented_surface():
    nodes, faces = _ellipsoid(5)  # 20 480 faces
    out = simplify_mesh(nodes, faces, 2000)
    assert out.faces_before == len(faces)
    assert 1998 <= out.faces_after <= 2000
    _check_closed_and_oriented(out.faces)
    euler = len(out.nodes) - len(out.faces) * 3 // 2 + len(out.faces)
    assert euler == 2  # still a sphere
    full, reduced = analyze_mesh(nodes, faces).values, analyze_mesh(out.nodes, out.faces).values
    assert reduced["volume"] == pytest.approx(full["volume"], rel=0.01)
    assert reduced["surface_area"] == pytest.approx(full["surface_area"], rel=0.01)
    for key in ("axis_S", "axis_I", "axis_L"):
        assert reduced[key] == pytest.approx(full[key], rel=0.02)


def test_the_same_input_gives_the_same_mesh_and_inputs_are_unchanged():
    nodes, faces = _ellipsoid(4)
    copy_nodes, copy_faces = nodes.copy(), faces.copy()
    first = simplify_mesh(nodes, faces, 500)
    second = simplify_mesh(nodes, faces, 500)
    np.testing.assert_array_equal(first.nodes, second.nodes)
    np.testing.assert_array_equal(first.faces, second.faces)
    np.testing.assert_array_equal(nodes, copy_nodes)
    np.testing.assert_array_equal(faces, copy_faces)


def test_flat_faces_reduce_without_turning_over():
    """A voxel-like mesh (all faces axis-aligned, many zero-cost edges)."""
    pytest.importorskip("skimage")
    from pyshape.voxel import mesh_label

    z, y, x = np.indices((30, 30, 30)) + 0.5
    nodes, faces = mesh_label((z - 15.3) ** 2 + (y - 14.8) ** 2 + (x - 15.1) ** 2 <= 100, 1.0)
    out = simplify_mesh(nodes, faces, 1000)
    assert out.faces_after <= 1000
    _check_closed_and_oriented(out.faces)
    volume = analyze_mesh(out.nodes, out.faces).values["volume"]
    assert volume == pytest.approx(analyze_mesh(nodes, faces).values["volume"], rel=0.01)


def test_separate_shells_stay_closed():
    nodes, faces = _ellipsoid(3)
    both_nodes = np.vstack([nodes, nodes + [10, 0, 0]])
    both_faces = np.vstack([faces, faces + len(nodes)])
    out = simplify_mesh(both_nodes, both_faces, 400)
    _check_closed_and_oriented(out.faces)
    assert out.nodes[:, 0].min() < 0 and out.nodes[:, 0].max() > 10  # both shells left


def test_open_boundary_is_kept():
    nodes, faces = _ellipsoid(3)
    keep = nodes[faces].mean(axis=1)[:, 2] < 0.5  # cut off the top: an open mesh
    open_faces = faces[keep]
    directed = np.concatenate([open_faces[:, [0, 1]], open_faces[:, [1, 2]], open_faces[:, [2, 0]]])
    keys, counts = np.unique(np.sort(directed, axis=1), axis=0, return_counts=True)
    boundary = nodes[np.unique(keys[counts == 1])]
    out = simplify_mesh(nodes, open_faces, 300)
    assert out.faces_after < len(open_faces)
    kept = {tuple(p) for p in out.nodes}
    assert all(tuple(p) in kept for p in boundary)


def test_small_target_stops_when_nothing_can_be_collapsed():
    nodes, faces = _ellipsoid(1)  # 80 faces
    out = simplify_mesh(nodes, faces, 4)
    assert 4 <= out.faces_after < 80
    _check_closed_and_oriented(out.faces)


def test_target_above_the_face_count_changes_nothing():
    nodes, faces = _ellipsoid(1)
    out = simplify_mesh(nodes, faces, 1000)
    assert out.faces_after == len(faces) and out.rounds == 0


@pytest.mark.parametrize("bad", [3, 0, -5, 2.5, True, "100"])
def test_invalid_target(bad):
    nodes, faces = _ellipsoid(1)
    with pytest.raises(ValueError, match="target_faces"):
        simplify_mesh(nodes, faces, bad)


def test_analyze_mesh_reduces_warns_and_records():
    nodes, faces = _ellipsoid(4)  # 5120 faces
    result = analyze_mesh(nodes, faces, decimate=1000)
    assert result.values["n_faces"] <= 1000
    assert result.decimate == 1000 and result.decimated_from == len(faces)
    assert result.decimation_kept == ["volume", "centroid", "inertia"]
    assert any(w.startswith(f"the mesh was reduced from {len(faces)} to ") for w in result.warnings)
    rows = dict((key, value) for key, value, _ in result.metadata_rows())
    assert rows["decimation"].startswith(f"quadric edge collapse, {len(faces)} to ")
    assert rows["decimation"].endswith("faces; volume, centroid and inertia kept")
    assert result.to_dict()["decimated_from"] == len(faces)
    # Nothing to reduce: no warning, nothing recorded.
    same = analyze_mesh(nodes, faces, decimate=10_000)
    assert same.decimated_from == 0 and not same.warnings
    assert "decimation" not in dict((k, v) for k, v, _ in same.metadata_rows())
    assert analyze_mesh(nodes, faces).decimate == 0


def _several_shells(kind):
    """A bumpy particle with a second shell: a cavity (wound either way), an
    overlapping particle, or every third face turned."""
    nodes, faces = _bumpy(4)
    if kind == "flipped faces":
        faces = faces.copy()
        faces[::3] = faces[::3, ::-1]
        return nodes, faces
    second = {"cavity outward": 0.5 * nodes, "cavity inward": 0.5 * nodes,
              "overlapping": nodes + [1.5, 0.0, 0.0]}[kind]
    second_faces = faces[:, ::-1] if kind == "cavity inward" else faces
    return np.vstack([nodes, second]), np.vstack([faces, second_faces + len(nodes)])


@pytest.mark.parametrize("cavities", ["fill", "keep"])
@pytest.mark.parametrize("kind", ["cavity outward", "cavity inward", "overlapping",
                                  "flipped faces"])
def test_analysis_keeps_the_properties_of_the_analysed_solid(kind, cavities):
    """The reduction works on the prepared solid, so the kept volume, centroid and
    inertia are those the analysis of the full mesh reports, whatever the shells."""
    if kind == "overlapping" or (cavities == "fill" and kind != "flipped faces"):
        pytest.importorskip("manifold3d")  # several shells united (pyshape-particles[mesh])
    nodes, faces = _several_shells(kind)
    full = analyze_mesh(nodes, faces, cavities=cavities).values
    result = analyze_mesh(nodes, faces, cavities=cavities, decimate=2000)
    assert result.decimation_kept == ["volume", "centroid", "inertia"]
    reduced = result.values
    size = full["volume"] ** (1 / 3)
    assert reduced["volume"] == pytest.approx(full["volume"], rel=1e-9)
    for axis in "xyz":
        assert abs(reduced[f"centroid_{axis}"] - full[f"centroid_{axis}"]) < 1e-9 * size
    for moment in ("inertia_I1", "inertia_I2", "inertia_I3"):
        assert reduced[moment] == pytest.approx(full[moment], rel=1e-9)


@pytest.mark.parametrize("bad", [1, -1, 3, 2.0, True])
def test_decimate_must_be_zero_or_a_face_count(bad):
    with pytest.raises(ValueError, match="decimate"):
        check_decimate(bad)
    assert check_decimate(0) == 0 and check_decimate(np.int64(10)) == 10


def test_mesh_moments_of_an_ellipsoid():
    nodes, faces = _ellipsoid(6, axes=(3.0, 2.0, 1.0))
    volume, centroid, second = mesh_moments(nodes + [1, 2, 3], faces)
    assert volume == pytest.approx(4 / 3 * np.pi * 6, rel=1e-3)
    np.testing.assert_allclose(centroid, [1, 2, 3], atol=1e-9)
    # Second moments of a solid ellipsoid: V a^2 / 5 along each axis.
    np.testing.assert_allclose(np.diag(second), volume * np.array([9, 4, 1]) / 5, rtol=3e-3)
    assert np.abs(second - np.diag(np.diag(second))).max() < 1e-9


@pytest.mark.parametrize("preserve", [("volume",), ("centroid",), ("inertia",),
                                      ("volume", "centroid", "inertia")])
def test_preserved_properties_are_exact(preserve):
    nodes, faces = _bumpy(5)
    reference = mesh_moments(nodes, faces)
    plain = simplify_mesh(nodes, faces, 1000)
    out = simplify_mesh(nodes, faces, 1000, preserve=preserve)
    assert out.preserved == preserve and not out.correction_note
    assert out.correction_residual < 1e-9
    np.testing.assert_array_equal(out.faces, plain.faces)  # same connectivity, moved vertices
    before = dict(zip(("volume", "centroid", "inertia"), _relative_errors(plain.nodes, plain.faces, reference)))
    after = dict(zip(("volume", "centroid", "inertia"), _relative_errors(out.nodes, out.faces, reference)))
    for name in preserve:
        assert after[name] < 1e-9 < before[name]
    # The surface moves by about the error of the reduction, not more.
    assert np.linalg.norm(out.nodes - plain.nodes, axis=1).max() < 0.05
    _check_closed_and_oriented(out.faces)


def test_volume_and_inertia_together_on_an_ellipsoid_are_close_but_not_exact():
    nodes, faces = _ellipsoid(5)
    out = simplify_mesh(nodes, faces, 500, preserve=("volume", "inertia"))
    assert out.preserved == ("volume", "inertia")
    assert 0 < out.correction_residual < 1e-4
    errors = _relative_errors(out.nodes, out.faces, mesh_moments(nodes, faces))
    assert errors[0] < 1e-4 and errors[2] < 1e-3


def test_correction_is_skipped_for_an_open_mesh_or_a_large_change():
    nodes, faces = _ellipsoid(3)
    keep = nodes[faces].mean(axis=1)[:, 2] < 0.5
    out = simplify_mesh(nodes, faces[keep], 300, preserve="volume")
    assert out.preserved == () and out.correction_note == "the mesh is not closed"
    nodes, faces = _bumpy(1)  # 80 faces down to 8: far too coarse to correct
    out = simplify_mesh(nodes, faces, 8, preserve=("volume", "centroid", "inertia"))
    assert out.preserved == () and out.correction_note.startswith(("matching", "the volume"))


def test_match_properties_alone():
    nodes, faces = _bumpy(4)
    shrunk = nodes * 0.99 + [0.01, 0, 0]
    moved, left = match_properties(shrunk, faces, nodes, faces)
    assert left < 1e-9
    errors = _relative_errors(moved, faces, mesh_moments(nodes, faces))
    assert max(errors) < 1e-9  # the moments are restored ...
    assert np.linalg.norm(moved - nodes, axis=1).max() < 0.05  # ... by a small movement
    same, left = match_properties(nodes, faces, nodes, faces, preserve=())
    assert left == 0 and np.array_equal(same, nodes)


@pytest.mark.parametrize("bad", ["mass", ("volume", "area")])
def test_invalid_preserve(bad):
    nodes, faces = _ellipsoid(1)
    with pytest.raises(ValueError, match="preserve"):
        simplify_mesh(nodes, faces, 20, preserve=bad)


def test_max_error_stops_the_reduction():
    nodes, faces = _bumpy(5)
    free = simplify_mesh(nodes, faces, 200)
    limit = free.max_collapse_error / 4
    limited = simplify_mesh(nodes, faces, 200, max_error=limit)
    assert limited.faces_after > free.faces_after
    assert 0 < limited.max_collapse_error <= limit
    assert simplify_mesh(nodes, faces, 200, max_error=0).faces_after > free.faces_after
    for bad in (-1.0, float("nan"), True, "1"):
        with pytest.raises(ValueError, match="max_error"):
            simplify_mesh(nodes, faces, 200, max_error=bad)
