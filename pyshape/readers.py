"""Built-in readers for tetrahedral meshes and point clouds (issue #49).

The original SHAPE takes a particle as a point cloud, a surface mesh, a
tetrahedral mesh or a voxel image. These readers bring the first and the
third to pySHAPE without new dependencies:

* tetrahedral (volume) meshes: Gmsh ``.msh`` (ASCII, versions 2 and 4.1),
  Abaqus ``.inp``, TetGen ``.ele`` (with its ``.node`` file) and medit
  ``.mesh``. The particle is the boundary of the tetrahedra
  (:func:`tetra_boundary`): the faces that belong to one tetrahedron only,
  oriented outwards. A file with triangles but no tetrahedra is read as a
  surface mesh.
* point clouds: ``.xyz`` and ``.pts`` text files, one point per line. The
  surface is the convex hull of the points (:func:`point_cloud_surface`),
  i.e. the boundary of their Delaunay triangulation, as with the Delaunay
  option of SHAPE; concavities are not represented.

Higher-order elements (10-node tetrahedra, 6-node triangles) are read by their
corner nodes.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike

VOLUME_MESH_EXTENSIONS = (".msh", ".inp", ".ele", ".mesh")
POINT_CLOUD_EXTENSIONS = (".xyz", ".pts")


class MeshFileError(ValueError):
    """A tetrahedral-mesh or point-cloud file cannot be read; the message gives the reason."""


# --- From elements to the analysed surface -----------------------------------

def tetra_boundary(nodes: ArrayLike, tetrahedra: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    """Vertices and outward triangles of the boundary of a tetrahedral mesh.

    A face shared by two tetrahedra is internal; the faces that belong to one
    tetrahedron only form the boundary, outer surface and cavity walls alike.
    Each tetrahedron is first given a positive orientation, so the boundary
    triangles point out of the material. Nodes not on the boundary are
    dropped, so vertex-based results (e.g. the PCA axes) match those of the
    same particle given as a surface mesh.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Node coordinates.
    tetrahedra : (T, 4) array_like of int
        Tetrahedra as 0-based node indices.

    Returns
    -------
    nodes : (K, 3) ndarray of float
        The boundary nodes.
    faces : (F, 3) ndarray of int
        Outward-oriented boundary triangles.

    Raises
    ------
    MeshFileError
        If there are no tetrahedra, or they have no boundary faces.
    """
    points = np.asarray(nodes, dtype=float)
    tets = np.array(tetrahedra, dtype=np.intp)[:, :4]
    if tets.size == 0:
        raise MeshFileError("no tetrahedra")
    p = points[tets]
    signed = np.einsum("ij,ij->i", np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), p[:, 3] - p[:, 0])
    tets[signed < 0] = tets[signed < 0][:, [0, 2, 1, 3]]
    a, b, c, d = tets.T
    # Outward faces of a positively oriented tetrahedron (a, b, c, d).
    faces = np.concatenate([np.stack(f, axis=1) for f in
                            ((b, c, d), (a, d, c), (a, b, d), (a, c, b))])
    _, first, counts = np.unique(np.sort(faces, axis=1), axis=0, return_index=True,
                                 return_counts=True)
    boundary = faces[np.sort(first[counts == 1])]
    if boundary.size == 0:
        raise MeshFileError("the tetrahedra have no boundary faces")
    return _compact(points, boundary)


def point_cloud_surface(points: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    """Vertices and outward triangles of the convex hull of a point cloud.

    This is the boundary of the Delaunay triangulation of the points, the
    surface SHAPE builds with its Delaunay option. Concavities are not
    represented: for a non-convex particle, reconstruct the surface with
    another tool and analyse the mesh. Needs SciPy (``pyshape-particles[analysis]``).

    Parameters
    ----------
    points : (N, 3) array_like of float
        The points, N >= 4.

    Returns
    -------
    nodes : (K, 3) ndarray of float
        The hull vertices.
    faces : (F, 3) ndarray of int
        Outward-oriented triangles.

    Raises
    ------
    MeshFileError
        For fewer than four points or points without three coordinates.
    ImportError
        If SciPy is not installed.
    """
    from .analysis import convex_hull_mesh

    cloud = np.asarray(points, dtype=float)
    if cloud.ndim != 2 or cloud.shape[1] != 3 or len(cloud) < 4:
        raise MeshFileError("a point cloud needs at least four points with three coordinates")
    try:
        return convex_hull_mesh(cloud)
    except ImportError as exc:
        raise ImportError("Closing a point cloud needs SciPy: pip install \"pyshape-particles[analysis]\"") from exc


def _compact(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    used, inverse = np.unique(faces, return_inverse=True)
    return points[used], inverse.reshape(faces.shape).astype(np.int32)


def _index(ids: np.ndarray, elements: np.ndarray, kind: str) -> np.ndarray:
    """Positions in ``ids`` of the node numbers in ``elements``."""
    order = np.argsort(ids, kind="stable")
    sorted_ids = ids[order]
    pos = np.searchsorted(sorted_ids, elements)
    pos = np.clip(pos, 0, len(ids) - 1)
    if not np.array_equal(sorted_ids[pos], elements):
        missing = elements[sorted_ids[pos] != elements][0]
        raise MeshFileError(f"{kind}: an element refers to node {int(missing)}, which is not defined")
    return order[pos]


def _finite(points: np.ndarray, kind: str) -> np.ndarray:
    if not np.isfinite(points).all():
        raise MeshFileError(f"{kind}: non-finite coordinate (NaN or infinity)")
    return points


def _surface(kind: str, ids, coords, tets, tris) -> tuple[np.ndarray, np.ndarray]:
    """(nodes, faces) of the particle from node numbers, coordinates and element lists."""
    ids = np.asarray(ids, dtype=np.int64)
    points = _finite(np.asarray(coords, dtype=float).reshape(-1, 3), kind)
    if len(np.unique(ids)) != len(ids):
        raise MeshFileError(f"{kind}: a node number is defined twice")
    if len(tets):
        tets = _index(ids, np.asarray(tets, dtype=np.int64), kind)
        return tetra_boundary(points, tets)
    if len(tris):
        tris = _index(ids, np.asarray(tris, dtype=np.int64), kind)
        return _compact(points, tris)
    raise MeshFileError(f"{kind}: no tetrahedra or triangles found")


def _numbers(line: str) -> list[float]:
    return [float(t) for t in line.replace(",", " ").split()]


# --- Gmsh .msh -------------------------------------------------------------------

# Element types: corner-node count of tetrahedra and triangles, by Gmsh type.
_GMSH_TETS = {4: 4, 11: 4, 29: 4, 30: 4, 31: 4}
_GMSH_TRIS = {2: 3, 9: 3, 20: 3, 21: 3, 22: 3, 23: 3, 24: 3, 25: 3}


def _sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("$"):
            name = stripped[1:]
            if name.startswith("End"):
                current = None
            else:
                current = sections.setdefault(name, [])
        elif current is not None and stripped:
            current.append(stripped)
    return sections


def read_gmsh(path: Path):
    sections = _sections(path.read_bytes().decode("latin-1"))
    if not sections.get("MeshFormat"):
        raise MeshFileError("Gmsh: no $MeshFormat section")
    fmt = sections["MeshFormat"][0].split()
    version = fmt[0]
    if len(fmt) > 1 and fmt[1] != "0":
        raise MeshFileError("Gmsh: binary .msh files are not read; save the mesh as ASCII")
    if "Nodes" not in sections or "Elements" not in sections:
        raise MeshFileError("Gmsh: $Nodes or $Elements section missing")
    try:
        if version.startswith("2"):
            ids, coords, tets, tris = _gmsh2(sections)
        elif version.startswith("4.1"):
            ids, coords, tets, tris = _gmsh41(sections)
        else:
            raise MeshFileError(f"Gmsh: format version {version} is not read; save as version 4.1 or 2.2")
    except (ValueError, IndexError) as exc:
        if isinstance(exc, MeshFileError):
            raise
        raise MeshFileError(f"Gmsh: malformed $Nodes or $Elements section ({exc})") from None
    return _surface("Gmsh", ids, coords, tets, tris)


def _gmsh2(sections):
    lines = sections["Nodes"]
    count = int(lines[0])
    rows = [lines[1 + i].split() for i in range(count)]
    ids = [int(r[0]) for r in rows]
    coords = [[float(v) for v in r[1:4]] for r in rows]
    tets, tris = [], []
    lines = sections["Elements"]
    for line in lines[1:1 + int(lines[0])]:
        values = [int(v) for v in line.split()]
        kind, ntags = values[1], values[2]
        corners = values[3 + ntags:]
        if kind in _GMSH_TETS:
            tets.append(corners[:4])
        elif kind in _GMSH_TRIS:
            tris.append(corners[:3])
    return ids, coords, tets, tris


def _gmsh41(sections):
    lines = sections["Nodes"]
    blocks = int(lines[0].split()[0])
    ids, coords, row = [], [], 1
    for _ in range(blocks):
        _, _, parametric, count = (int(v) for v in lines[row].split())
        row += 1
        ids += [int(v) for v in lines[row:row + count]]
        coords += [[float(v) for v in line.split()[:3]] for line in lines[row + count:row + 2 * count]]
        row += 2 * count
    tets, tris = [], []
    lines = sections["Elements"]
    blocks, row = int(lines[0].split()[0]), 1
    for _ in range(blocks):
        _, _, kind, count = (int(v) for v in lines[row].split())
        rows = [[int(v) for v in line.split()[1:]] for line in lines[row + 1:row + 1 + count]]
        row += 1 + count
        if kind in _GMSH_TETS:
            tets += [r[:4] for r in rows]
        elif kind in _GMSH_TRIS:
            tris += [r[:3] for r in rows]
    return ids, coords, tets, tris


# --- Abaqus .inp -----------------------------------------------------------------

_INP_TYPE = re.compile(r"type\s*=\s*([A-Za-z0-9]+)", re.IGNORECASE)


def read_abaqus(path: Path):
    """Nodes and C3D4/C3D10 (or S3-type triangle) elements of a flat Abaqus input file.

    All ``*NODE`` and ``*ELEMENT`` blocks are read; a file built of parts and
    instances is read only if its node numbers are unique across them.
    """
    ids, coords, tets, tris = [], [], [], []
    mode, pending = None, []
    for number, raw in enumerate(path.read_text(encoding="latin-1").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("**"):
            continue
        if line.startswith("*"):
            keyword = line[1:].split(",")[0].strip().upper()
            mode = None
            if keyword == "NODE":
                mode = "node"
            elif keyword == "ELEMENT":
                match = _INP_TYPE.search(line)
                element = match.group(1).upper() if match else ""
                if element.startswith(("C3D4", "C3D10")):
                    mode = "tet"
                elif re.match(r"(S3|STRI3|M3D3|R3D3|SFM3D3|DS3)", element):
                    mode = "tri"
            continue
        if mode is None:
            continue
        try:
            values = _numbers(line)
        except ValueError:
            raise MeshFileError(f"Abaqus, line {number}: not a list of numbers") from None
        if mode == "node":
            if len(values) < 4:
                raise MeshFileError(f"Abaqus, line {number}: a node needs a number and three coordinates")
            ids.append(int(values[0]))
            coords.append(values[1:4])
            continue
        pending += values  # an element may continue on the next line
        if line.endswith(","):
            continue
        record, pending = [int(v) for v in pending], []
        if mode == "tet" and len(record) >= 5:
            tets.append(record[1:5])
        elif mode == "tri" and len(record) >= 4:
            tris.append(record[1:4])
        else:
            raise MeshFileError(f"Abaqus, line {number}: too few nodes for the element")
    return _surface("Abaqus", ids, coords, tets, tris)


# --- TetGen .node / .ele -------------------------------------------------------

def _rows(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text(encoding="latin-1").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            rows.append(_numbers(line))
    return rows


def read_tetgen(path: Path):
    """A TetGen ``.ele`` file and the ``.node`` file of the same name."""
    node_path = path.with_suffix(".node")
    if not node_path.is_file():
        raise MeshFileError(f"TetGen: {node_path.name}, with the nodes of {path.name}, not found")
    try:
        nodes = _rows(node_path)
        count, dim = int(nodes[0][0]), int(nodes[0][1])
        if dim != 3:
            raise MeshFileError(f"TetGen: {node_path.name} has dimension {dim}, not 3")
        node_rows = nodes[1:1 + count]
        ids = [int(r[0]) for r in node_rows]
        coords = [r[1:4] for r in node_rows]
        elements = _rows(path)
        count = int(elements[0][0])
        tets = [[int(v) for v in r[1:5]] for r in elements[1:1 + count]]
    except (ValueError, IndexError) as exc:
        if isinstance(exc, MeshFileError):
            raise
        raise MeshFileError(f"TetGen: malformed {node_path.name} or {path.name} ({exc})") from None
    if len(ids) != len(node_rows) or any(len(c) != 3 for c in coords) or any(len(t) != 4 for t in tets):
        raise MeshFileError("TetGen: a line has too few values")
    return _surface("TetGen", ids, coords, tets, [])


# --- medit .mesh -----------------------------------------------------------------

def read_medit(path: Path):
    """``Vertices``, ``Tetrahedra`` and ``Triangles`` of an ASCII medit (INRIA) ``.mesh`` file."""
    text = path.read_text(encoding="latin-1")
    tokens = [t for line in text.splitlines() for t in line.split("#", 1)[0].split()]
    vertices = tets = tris = None
    i = 0
    try:
        while i < len(tokens):
            key = tokens[i].lower()
            i += 1
            if key == "dimension":
                if tokens[i] != "3":
                    raise MeshFileError(f"medit: dimension {tokens[i]}, not 3")
                i += 1
            elif key in ("vertices", "tetrahedra", "triangles"):
                count = int(tokens[i])
                width = {"vertices": 4, "tetrahedra": 5, "triangles": 4}[key]
                block = np.array(tokens[i + 1:i + 1 + count * width], dtype=float).reshape(count, width)
                i += 1 + count * width
                if key == "vertices":
                    vertices = block[:, :3]
                elif key == "tetrahedra":
                    tets = block[:, :4].astype(np.int64)
                else:
                    tris = block[:, :3].astype(np.int64)
    except (ValueError, IndexError) as exc:
        if isinstance(exc, MeshFileError):
            raise
        raise MeshFileError(f"medit: malformed file ({exc})") from None
    if vertices is None:
        raise MeshFileError("medit: no Vertices section")
    ids = np.arange(1, len(vertices) + 1)
    empty = np.empty((0, 3), dtype=np.int64)
    return _surface("medit", ids, vertices, tets if tets is not None else empty,
                    tris if tris is not None else empty)


# --- Point clouds ----------------------------------------------------------------

def read_points(path: Path) -> np.ndarray:
    """Points of an ``.xyz`` or ``.pts`` file: the first three numbers of each line.

    Separators may be spaces, tabs, commas or semicolons; further columns
    (normals, colours, intensity) are ignored, as are lines with fewer than
    three numbers (a point count, a header).
    """
    points = []
    for line in path.read_text(encoding="latin-1").splitlines():
        try:
            values = _numbers(line.split("#", 1)[0].replace(";", " "))
        except ValueError:
            continue
        if len(values) >= 3:
            points.append(values[:3])
    cloud = np.asarray(points, dtype=float).reshape(-1, 3)
    if len(cloud) < 4:
        raise MeshFileError(f"point cloud: {len(cloud)} points read, at least four are needed")
    return _finite(cloud, "point cloud")


READERS = {".msh": read_gmsh, ".inp": read_abaqus, ".ele": read_tetgen, ".mesh": read_medit}
