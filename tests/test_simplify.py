"""Mesh reduction by quadric edge collapse (issue #48)."""
import numpy as np
import pytest

from pyshape import analyze_mesh, simplify_mesh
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
    assert any(w.startswith(f"the mesh was reduced from {len(faces)} to ") for w in result.warnings)
    rows = dict((key, value) for key, value, _ in result.metadata_rows())
    assert rows["decimation"].startswith(f"quadric edge collapse, {len(faces)} to ")
    assert result.to_dict()["decimated_from"] == len(faces)
    # Nothing to reduce: no warning, nothing recorded.
    same = analyze_mesh(nodes, faces, decimate=10_000)
    assert same.decimated_from == 0 and not same.warnings
    assert "decimation" not in dict((k, v) for k, v, _ in same.metadata_rows())
    assert analyze_mesh(nodes, faces).decimate == 0


@pytest.mark.parametrize("bad", [1, -1, 3, 2.0, True])
def test_decimate_must_be_zero_or_a_face_count(bad):
    with pytest.raises(ValueError, match="decimate"):
        check_decimate(bad)
    assert check_decimate(0) == 0 and check_decimate(np.int64(10)) == 10
