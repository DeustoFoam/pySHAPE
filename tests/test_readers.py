"""Tetrahedral meshes and point clouds as inputs (issue #49)."""
import itertools

import numpy as np
import pytest

from pyshape import MeshFileError, analyze_file, analyze_mesh, io, load_geometry, tetra_boundary


def _cube_tets():
    """Cube [0, 2]^3 on a 3 x 3 x 3 grid of nodes, cut into 48 tetrahedra.

    The centre node (1, 1, 1) is inside, so it is not on the boundary; half
    of the tetrahedra are negatively oriented, as meshers may leave them.
    """
    nodes = np.array(list(itertools.product(range(3), repeat=3)), dtype=float)
    number = {tuple(p): i for i, p in enumerate(nodes.astype(int))}
    tets = []
    for corner in itertools.product(range(2), repeat=3):
        for order in itertools.permutations(range(3)):
            path = [np.array(corner)]
            for axis in order:
                step = path[-1].copy()
                step[axis] += 1
                path.append(step)
            tets.append([number[tuple(p)] for p in path])
    return nodes, np.array(tets)


NODES, TETS = _cube_tets()


def _check_cube(geometry):
    assert geometry.reader == io.READER_BUILTIN_VOLUME
    assert len(geometry.nodes) == 26  # the centre node is dropped
    assert len(geometry.faces) == 48  # 6 sides x 4 squares x 2 triangles
    result = analyze_mesh(geometry.nodes, geometry.faces)
    assert result.values["volume"] == pytest.approx(8.0)
    assert result.values["surface_area"] == pytest.approx(24.0)


def test_tetra_boundary_is_outward_and_drops_interior_nodes():
    nodes, faces = tetra_boundary(NODES, TETS)
    assert len(nodes) == 26 and len(faces) == 48
    tri = nodes[faces]
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    assert signed == pytest.approx(8.0)  # outward triangles give a positive volume


def _write_gmsh2(path, tets=TETS, tris=None):
    lines = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$Nodes", str(len(NODES))]
    lines += [f"{i + 10} {x} {y} {z}" for i, (x, y, z) in enumerate(NODES)]
    elements = [(4, t) for t in tets] + [(2, t) for t in (tris if tris is not None else [])]
    lines += ["$EndNodes", "$Elements", str(len(elements))]
    lines += [f"{k + 1} {kind} 2 0 1 " + " ".join(str(n + 10) for n in t)
              for k, (kind, t) in enumerate(elements)]
    lines += ["$EndElements"]
    path.write_text("\n".join(lines) + "\n")
    return path


def _write_gmsh41(path):
    n = len(NODES)
    lines = ["$MeshFormat", "4.1 0 8", "$EndMeshFormat", "$Nodes", f"1 {n} 1 {n}", f"3 1 0 {n}"]
    lines += [str(i + 1) for i in range(n)]
    lines += [f"{x} {y} {z}" for x, y, z in NODES]
    # A surface block of triangles, as Gmsh writes for physical surfaces: ignored.
    lines += ["$EndNodes", "$Elements", f"2 {len(TETS) + 1} 1 {len(TETS) + 1}",
              "2 1 2 1", "1 1 2 3", f"3 1 4 {len(TETS)}"]
    lines += [f"{k + 2} " + " ".join(str(v + 1) for v in t) for k, t in enumerate(TETS)]
    lines += ["$EndElements"]
    path.write_text("\n".join(lines) + "\n")
    return path


def _write_abaqus(path):
    lines = ["*Heading", "** cube", "*Node"]
    lines += [f"{i + 1}, {x}, {y}, {z}" for i, (x, y, z) in enumerate(NODES)]
    lines += ["*Element, type=C3D4, elset=cube"]
    for k, t in enumerate(TETS):
        a, b, c, d = (v + 1 for v in t)
        # Every other element continues on a second line.
        lines += [f"{k + 1}, {a}, {b}, {c}, {d}"] if k % 2 else [f"{k + 1}, {a}, {b},", f"{c}, {d}"]
    lines += ["*Solid Section, elset=cube, material=steel", ","]
    path.write_text("\n".join(lines) + "\n")
    return path


def _write_tetgen(path):
    node = path.with_suffix(".node")
    node.write_text(f"{len(NODES)} 3 0 1  # nodes\n" + "".join(
        f"{i} {x} {y} {z} 1\n" for i, (x, y, z) in enumerate(NODES)))
    path.write_text(f"{len(TETS)} 4 0\n" + "".join(
        f"{k} " + " ".join(map(str, t)) + "\n" for k, t in enumerate(TETS)))
    return path


def _write_medit(path):
    lines = ["MeshVersionFormatted 1", "", "Dimension 3", "", "Vertices", str(len(NODES))]
    lines += [f"{x} {y} {z} 0" for x, y, z in NODES]
    lines += ["Tetrahedra", str(len(TETS))] + [" ".join(str(v + 1) for v in t) + " 1" for t in TETS]
    lines += ["End"]
    path.write_text("\n".join(lines) + "\n")
    return path


@pytest.mark.parametrize("name, writer", [
    ("cube.msh", _write_gmsh2), ("cube41.msh", _write_gmsh41), ("cube.inp", _write_abaqus),
    ("cube.ele", _write_tetgen), ("cube.mesh", _write_medit),
])
def test_tetrahedral_formats(tmp_path, name, writer):
    _check_cube(load_geometry(writer(tmp_path / name)))


def test_analyze_file_records_the_reader(tmp_path):
    result = analyze_file(_write_gmsh2(tmp_path / "cube.msh"))
    assert result.reader == "builtin-volume-mesh"
    assert result.values["volume"] == pytest.approx(8.0)


def test_gmsh_surface_mesh(tmp_path):
    nodes, faces = tetra_boundary(NODES, TETS)
    # Triangles only, numbered in the original node list: read as a surface.
    full = {tuple(p): i for i, p in enumerate(NODES)}
    tris = [[full[tuple(nodes[v])] for v in f] for f in faces]
    geometry = load_geometry(_write_gmsh2(tmp_path / "surface.msh", tets=[], tris=tris))
    assert len(geometry.faces) == 48
    assert analyze_mesh(geometry.nodes, geometry.faces).values["volume"] == pytest.approx(8.0)


@pytest.mark.parametrize("name, text, message", [
    ("a.msh", "$MeshFormat\n4.1 1 8\n$EndMeshFormat\n", "binary"),
    ("a.msh", "$MeshFormat\n3.0 0 8\n$EndMeshFormat\n$Nodes\n$EndNodes\n$Elements\n$EndElements\n",
     "version 3.0"),
    ("a.msh", "$Nodes\n$EndNodes\n", "MeshFormat"),
    ("a.inp", "*Node\n1, 0, 0, 0\n*Element, type=C3D4\n1, 1, 2, 3, 4\n", "node 2"),
    ("a.inp", "*Node\n1, 0, 0, 0\n", "no tetrahedra or triangles"),
    ("a.mesh", "MeshVersionFormatted 1\nDimension 2\n", "dimension 2"),
    ("a.xyz", "0 0 0\n1 0 0\n0 1 0\n", "3 points"),
])
def test_malformed_files(tmp_path, name, text, message):
    path = tmp_path / name
    path.write_text(text)
    with pytest.raises(MeshFileError, match=message):
        load_geometry(path)


def test_tetgen_needs_its_node_file(tmp_path):
    path = tmp_path / "cube.ele"
    path.write_text("1 4 0\n0 0 1 2 3\n")
    with pytest.raises(MeshFileError, match="cube.node"):
        load_geometry(path)


def _cloud():
    rng = np.random.default_rng(1)
    surface = rng.normal(size=(400, 3))
    surface /= np.linalg.norm(surface, axis=1, keepdims=True)
    inside = rng.uniform(-0.5, 0.5, size=(100, 3))
    return np.vstack([surface, inside]) * 2 + [5, -1, 3]


def test_point_cloud_xyz(tmp_path):
    pytest.importorskip("scipy")
    points = _cloud()
    path = tmp_path / "grain.xyz"
    # A header, colour columns and comma separators: only x, y, z are read.
    path.write_text("x,y,z,r,g,b\n" + "".join(f"{x},{y},{z},255,0,0\n" for x, y, z in points))
    geometry = load_geometry(path)
    assert geometry.reader == io.READER_BUILTIN_POINTS
    assert any("convex hull" in w for w in geometry.warnings)
    from scipy.spatial import ConvexHull

    result = analyze_mesh(geometry.nodes, geometry.faces)
    assert result.values["volume"] == pytest.approx(ConvexHull(points).volume)
    assert result.values["convexity"] == pytest.approx(1.0)


def test_point_cloud_pts_with_count_line(tmp_path):
    pytest.importorskip("scipy")
    points = _cloud()
    path = tmp_path / "grain.pts"
    path.write_text(f"{len(points)}\n" + "".join(f"{x} {y} {z} 12 200 200 200\n" for x, y, z in points))
    result = analyze_file(path)
    assert result.reader == "builtin-point-cloud"
    assert result.warnings and "concavities" in result.warnings[0]
