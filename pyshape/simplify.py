"""Mesh reduction by quadric edge collapse, in NumPy only (issue #48).

Dense meshes, e.g. from high-resolution scans, make the analysis slow (the
minimum-volume box grows faster than linearly with the number of convex-hull
vertices). :func:`simplify_mesh` reduces a triangle mesh to a target number of
faces by collapsing edges, each into the point that minimises the sum of the
squared distances to the planes of the original faces around it (quadric error
metric, Garland and Heckbert 1997).

The classical algorithm collapses one edge at a time from a priority queue;
in Python that is too slow to pay off before an analysis. Here the edges are
collapsed in rounds: each round selects the edges that are the cheapest
within two edges of their end points, so that no two of them share a face or
a neighbour, checks each of them (link condition, no face turned over, no
open-boundary or non-manifold vertex moved) and collapses all of them at
once. The face count therefore drops by a constant fraction per round.

The result is a closed mesh when the input is closed. Collapses that would
change its topology are refused, so a mesh may stop above the target when
no valid edge is left; the returned :class:`Simplification` says how many
faces remain.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from numpy.typing import ArrayLike

#: Smallest number of faces a mesh is reduced to (a tetrahedron).
MIN_FACES = 4
#: A collapse is refused if a remaining face would turn by more than this
#: angle (its normal's dot product with the old one below the cosine).
MAX_TURN_COS = 0.2
#: Selection passes per round (more passes: more collapses per round, fewer rounds).
SELECTION_PASSES = 3


@dataclass
class Simplification:
    """Outcome of :func:`simplify_mesh`: the mesh and how it was reduced.

    Attributes
    ----------
    nodes : (N, 3) ndarray of float
        Vertices of the reduced mesh (unused vertices removed).
    faces : (M, 3) ndarray of int
        Its triangles; ``faces_after`` is ``len(faces)``.
    faces_before : int
        Number of faces of the input.
    rounds : int
        Rounds of collapses made.
    max_collapse_error : float
        Largest error of a collapse made, in mesh units (0 if nothing was
        collapsed); see ``max_error`` of :func:`simplify_mesh`.
    preserved : tuple of str
        Properties of the original mesh that the reduced mesh keeps exactly.
    correction_residual : float
        Relative error of the preserved properties left after the correction
        (about 1e-12 when exact).
    correction_note : str
        Why a requested correction was not applied ("" if it was, or none was
        asked).
    """

    nodes: np.ndarray
    faces: np.ndarray
    faces_before: int
    rounds: int
    #: Largest error of a collapse made: the root mean square distance, weighted
    #: by area, from the collapse point to the planes of the original faces
    #: around the collapsed edge (mesh units; 0 if nothing was collapsed).
    max_collapse_error: float = 0.0
    #: Properties of the original mesh that the reduced mesh keeps exactly
    #: (see :func:`match_properties`).
    preserved: tuple = ()
    #: Relative error of the preserved properties left after the correction
    #: (see :func:`match_properties`; about 1e-12 when exact).
    correction_residual: float = 0.0
    #: Why a requested correction was not applied ("" if it was, or none was asked).
    correction_note: str = ""

    @property
    def faces_after(self) -> int:
        return len(self.faces)


def _plane_quadrics(points: np.ndarray, tri: np.ndarray):
    """Area-weighted quadric (A, b, c) of each vertex from the planes of its faces,
    and the sum of the weights (the area of the faces around it)."""
    p0, p1, p2 = points[tri[:, 0]], points[tri[:, 1]], points[tri[:, 2]]
    cross = np.cross(p1 - p0, p2 - p0)
    double_area = np.linalg.norm(cross, axis=1)
    normal = np.divide(cross, double_area[:, None], out=np.zeros_like(cross),
                       where=double_area[:, None] > 0)
    d = -np.einsum("ij,ij->i", normal, p0)
    weight = 0.5 * double_area
    face_a = weight[:, None, None] * normal[:, :, None] * normal[:, None, :]
    face_b = (weight * d)[:, None] * normal
    face_c = weight * d * d
    n = len(points)
    big_a, big_b, big_c = np.zeros((n, 3, 3)), np.zeros((n, 3)), np.zeros(n)
    big_w = np.zeros(n)
    for corner in range(3):
        np.add.at(big_a, tri[:, corner], face_a)
        np.add.at(big_b, tri[:, corner], face_b)
        np.add.at(big_c, tri[:, corner], face_c)
        np.add.at(big_w, tri[:, corner], weight)
    return big_a, big_b, big_c, big_w


def _cost(a, b, c, x):
    """x^T A x + 2 b.x + c for stacked quadrics and points."""
    return np.einsum("ni,nij,nj->n", x, a, x) + 2 * np.einsum("ni,ni->n", b, x) + c


def _placement(qa, qb, qc, pa, pb):
    """Collapse point and cost of each edge: the quadric optimum if it is well
    defined and near the edge, else the best of the two end points and the midpoint."""
    mid = 0.5 * (pa + pb)
    length = np.linalg.norm(pb - pa, axis=1)
    candidates = [pa, pb, mid]
    costs = [_cost(qa, qb, qc, x) for x in candidates]
    best = np.argmin(np.stack(costs), axis=0)
    point = np.choose(best[:, None], candidates)
    cost = np.min(np.stack(costs), axis=0)
    scale = np.trace(qa, axis1=1, axis2=2) / 3
    det = np.linalg.det(qa)
    ok = np.abs(det) > 1e-9 * np.maximum(scale, 1e-300) ** 3
    if ok.any():
        optimum = -np.linalg.solve(qa[ok], qb[ok][:, :, None])[:, :, 0]
        near = np.linalg.norm(optimum - mid[ok], axis=1) <= length[ok]
        optimum_cost = _cost(qa[ok], qb[ok], qc[ok], optimum)
        better = near & (optimum_cost < cost[ok])
        index = np.flatnonzero(ok)[better]
        point[index] = optimum[better]
        cost[index] = optimum_cost[better]
    return point, np.maximum(cost, 0.0)


def _closed(tri) -> bool:
    """Every edge is shared by exactly two faces."""
    edges = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    counts = np.unique(edges, axis=0, return_counts=True)[1]
    return bool(len(counts)) and bool((counts == 2).all())


def _normals(points, tri):
    p0, p1, p2 = points[tri[:, 0]], points[tri[:, 1]], points[tri[:, 2]]
    return np.cross(p1 - p0, p2 - p0)


def simplify_mesh(nodes: ArrayLike, faces: ArrayLike, target_faces: int, *,
                  preserve=(), max_error: Optional[float] = None,
                  max_rounds: int = 10_000) -> Simplification:
    """Reduce a triangle mesh to about ``target_faces`` faces by quadric edge collapse.

    Edges on an open boundary or a non-manifold edge, and the vertices on
    them, are kept. The reduction stops at the target (it may end a few faces
    below it, since each collapse removes two) or when no edge can be collapsed
    without changing the topology or turning a face over. Unused vertices are
    removed.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates.
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.
    target_faces : int
        Number of faces to reduce to (at least 4).
    preserve : iterable of str, default ()
        Properties of the original mesh that the reduced mesh keeps exactly: any
        of ``"volume"``, ``"centroid"`` and ``"inertia"`` (the inertia tensor
        about the centroid, so the principal moments and axes). They are matched
        after the reduction by :func:`match_properties`, which moves the vertices
        slightly along the surface normals. A closed mesh is needed, and the
        properties are those of the mesh as given: a mesh with several shells
        (nested, overlapping, or wound inconsistently) should first be prepared
        with :func:`pyshape.prepare_solid`, as ``analyze_mesh`` and the Simplify
        page do, so that they are those of the analysed solid. If the correction
        fails, the uncorrected mesh is returned and ``correction_note`` says why.
    max_error : float, optional
        Refuse collapses whose error is larger (mesh units): the root mean
        square distance, weighted by area, from the collapse point to the planes
        of the original faces around the edge. The reduction then stops above the
        target when every remaining edge would exceed it. None: no limit.
    max_rounds : int, default 10000
        Most rounds of collapses (each round collapses many independent edges).

    Returns
    -------
    Simplification
        The reduced mesh and how it was reduced.

    Raises
    ------
    ValueError
        For arrays that are not (N, 3) and (M, 3), ``target_faces`` below 4,
        a negative or non-finite ``max_error``, or an unknown name in
        ``preserve``.
    """
    points = np.array(nodes, dtype=float)
    tri = np.array(faces, dtype=np.intp)
    if points.ndim != 2 or points.shape[1] != 3 or tri.ndim != 2 or tri.shape[1] != 3:
        raise ValueError("nodes must be (N, 3) and faces (M, 3)")
    if isinstance(target_faces, bool) or not isinstance(target_faces, (int, np.integer)) \
            or target_faces < MIN_FACES:
        raise ValueError(f"target_faces must be an integer of at least {MIN_FACES}")
    preserve = check_preserve(preserve)
    if max_error is not None:
        if isinstance(max_error, bool) or not isinstance(max_error, (int, float, np.number)) \
                or not np.isfinite(max_error) or max_error < 0:
            raise ValueError("max_error must be a distance of at least 0, or None")
        max_error = float(max_error)
    before = len(tri)
    original_points, original_tri = points.copy(), tri.copy()
    qa, qb, qc, qw = _plane_quadrics(points, tri)
    worst = 0.0
    rounds = 0
    n = len(points)
    blocked = np.zeros(0, dtype=np.int64)  # codes of edges refused earlier
    retried = False
    cache_code = np.zeros(0, dtype=np.int64)  # collapse points of the last round, by edge code
    cache_point, cache_cost = np.zeros((0, 3)), np.zeros(0)
    changed = np.zeros(n, dtype=bool)  # vertices moved (or given new quadrics) last round
    span = float(np.ptp(points, axis=0).max()) if len(points) else 1.0
    tiny = 1e-30 + (span * span) * 1e-12  # keeps the tie-breaker positive at zero cost
    while len(tri) > target_faces and rounds < max_rounds:
        # Edges, their face counts and the vertices that must stay.
        directed = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        code = (np.minimum(directed[:, 0], directed[:, 1]).astype(np.int64) * n
                + np.maximum(directed[:, 0], directed[:, 1]))
        code, counts = np.unique(code, return_counts=True)  # sorted undirected edges
        pairs = np.stack([code // n, code % n], axis=1).astype(np.intp)
        edges = pairs
        frozen = np.zeros(n, dtype=bool)
        frozen[edges[counts != 2].ravel()] = True
        candidate = ~(frozen[edges[:, 0]] | frozen[edges[:, 1]])
        if len(blocked):
            candidate &= ~np.isin(code, blocked, assume_unique=True)
        edges = edges[candidate]
        edge_code = code[candidate]
        if len(edges) == 0:
            if len(blocked) and not retried:  # neighbourhoods changed: try them again once
                blocked, retried = blocked[:0], True
                continue
            break
        u, v = edges[:, 0], edges[:, 1]
        # Collapse points: reused for edges whose end points did not change.
        point = np.empty((len(edges), 3))
        cost = np.empty(len(edges))
        hit = np.zeros(len(edges), dtype=bool)
        if len(cache_code):
            at = np.minimum(np.searchsorted(cache_code, edge_code), len(cache_code) - 1)
            hit = (cache_code[at] == edge_code) & ~changed[u] & ~changed[v]
            point[hit], cost[hit] = cache_point[at[hit]], cache_cost[at[hit]]
        miss = ~hit
        if miss.any():
            mu, mv = u[miss], v[miss]
            point[miss], cost[miss] = _placement(qa[mu] + qa[mv], qb[mu] + qb[mv],
                                                 qc[mu] + qc[mv], points[mu], points[mv])
        cache_code, cache_point, cache_cost = edge_code, point, cost
        changed[:] = False
        if max_error is not None:
            fits = cost <= max_error * max_error * (qw[u] + qw[v])
            if not fits.all():
                edges, edge_code, point, cost = edges[fits], edge_code[fits], point[fits], cost[fits]
                u, v = edges[:, 0], edges[:, 1]
            if len(edges) == 0:
                if len(blocked) and not retried:
                    blocked, retried = blocked[:0], True
                    continue
                break
        # The cheapest edges are collapsed first. Ties (e.g. zero cost on flat
        # parts) are broken by a fixed pseudo-random number of each edge, or the
        # vertex order, which follows space, would leave few local minima; the
        # tie-breaker is far below any meaningful difference in cost.
        jitter = ((edge_code * 2654435761) % 4294967291).astype(float) / 4294967291.0
        rank = cost + (1e-12 * (cost.max() + tiny)) * (1.0 + jitter)
        # An edge is selected if no eligible edge touching its end points or
        # their neighbours is cheaper, so that selected edges are two edges
        # apart. A few passes, each among the edges still far enough from the
        # ones already selected, select more edges per round.
        big = np.inf
        all_u = np.concatenate([pairs[:, 0], pairs[:, 1]])
        all_v = np.concatenate([pairs[:, 1], pairs[:, 0]])
        eligible = np.ones(len(edges), dtype=bool)
        covered = np.zeros(n, dtype=bool)
        chosen = []
        for _ in range(SELECTION_PASSES):
            r = np.where(eligible, rank, big)
            own = np.full(n, big)
            np.minimum.at(own, u, r)
            np.minimum.at(own, v, r)
            near = own.copy()
            np.minimum.at(near, all_u, own[all_v])
            new = np.flatnonzero(eligible & (rank == near[u]) & (rank == near[v]))
            # Equal ranks (rounding) could select two edges next to each other:
            # drop any edge with an end point shared with or next to another's.
            mark = np.full(n, -1, dtype=np.intp)
            np.maximum.at(mark, u[new], np.arange(len(new)))
            np.maximum.at(mark, v[new], np.arange(len(new)))
            low = np.full(n, len(new), dtype=np.intp)
            np.minimum.at(low, u[new], np.arange(len(new)))
            np.minimum.at(low, v[new], np.arange(len(new)))
            clash = np.zeros(len(new), dtype=bool)
            shared = (mark >= 0) & (low != mark)
            clash[mark[shared]] = clash[low[shared]] = True
            mx, my = mark[all_u], mark[all_v]
            adjacent = (mx >= 0) & (my >= 0) & (mx != my)
            clash[mx[adjacent]] = True
            new = new[~clash]
            if len(new) == 0:
                break
            chosen.append(new)
            ends = np.zeros(n, dtype=bool)
            ends[u[new]] = True
            ends[v[new]] = True
            covered |= ends
            covered[all_u[ends[all_v]]] = True
            eligible &= ~covered[u] & ~covered[v]
        sel = np.concatenate(chosen) if chosen else np.zeros(0, dtype=np.intp)
        # Do not overshoot the target: each collapse removes two faces.
        allowed = max(1, (len(tri) - target_faces + 1) // 2)
        if len(sel) > allowed:
            sel = sel[np.argsort(rank[sel])[:allowed]]
        su, sv, new_point = u[sel], v[sel], point[sel]
        edge_of = np.full(n, -1, dtype=np.intp)
        edge_of[su] = np.arange(len(sel))
        edge_of[sv] = np.arange(len(sel))
        # Link condition: the end points share exactly the two opposite vertices.
        is_u = np.zeros(n, dtype=bool)
        is_u[su] = True
        both = np.concatenate([pairs, pairs[:, ::-1]])
        from_u = both[is_u[both[:, 0]]]                 # (su[e], neighbour x)
        e_index = edge_of[from_u[:, 0]]
        x, other = from_u[:, 1], sv[e_index]
        query = np.minimum(x, other).astype(np.int64) * n + np.maximum(x, other)
        at = np.minimum(np.searchsorted(code, query), len(code) - 1)
        found = (x != other) & (code[at] == query)
        common = np.bincount(e_index[found], minlength=len(sel))
        valid = common == 2
        # No remaining face may turn over.
        touched = edge_of[tri]                      # (faces, 3): edge id of each corner or -1
        face_edge = touched.max(axis=1)
        moving = face_edge >= 0
        removed = moving & ((tri == su[np.maximum(face_edge, 0)][:, None]).any(axis=1)
                            & (tri == sv[np.maximum(face_edge, 0)][:, None]).any(axis=1))
        keep_faces = np.flatnonzero(moving & ~removed)
        if len(keep_faces):
            old = tri[keep_faces]
            e_face = face_edge[keep_faces]
            corner_moves = touched[keep_faces] >= 0
            before_normal = _normals(points, old)
            positions = points[old]
            positions[corner_moves] = new_point[e_face[:, None].repeat(3, axis=1)[corner_moves]]
            after_normal = np.cross(positions[:, 1] - positions[:, 0],
                                    positions[:, 2] - positions[:, 0])
            nb = np.linalg.norm(before_normal, axis=1)
            na = np.linalg.norm(after_normal, axis=1)
            dot = np.einsum("ij,ij->i", before_normal, after_normal)
            bad = (na <= 1e-12 * np.maximum(nb, 1e-300)) | (dot < MAX_TURN_COS * na * nb)
            refused = np.zeros(len(sel), dtype=bool)
            np.logical_or.at(refused, e_face[bad], True)
            valid &= ~refused
        # Refused edges stay the cheapest around them and would be selected
        # again: set them aside, so that their neighbours get their turn.
        blocked = np.union1d(blocked, edge_code[sel[~valid]])
        rounds += 1
        if not valid.any():
            continue
        retried = False
        done = sel[valid]
        error = np.sqrt(cost[done] / np.maximum(qw[u[done]] + qw[v[done]], 1e-300))
        worst = max(worst, float(error.max()))
        su, sv, new_point = su[valid], sv[valid], new_point[valid]
        # Collapse: sv into su at the new point, quadrics added.
        points[su] = new_point
        changed[su] = True
        qa[su] += qa[sv]
        qb[su] += qb[sv]
        qc[su] += qc[sv]
        qw[su] += qw[sv]
        remap = np.arange(n)
        remap[sv] = su
        tri = remap[tri]
        degenerate = (tri[:, 0] == tri[:, 1]) | (tri[:, 1] == tri[:, 2]) | (tri[:, 2] == tri[:, 0])
        tri = tri[~degenerate]
    used = np.unique(tri)
    index = np.full(n, -1, dtype=np.intp)
    index[used] = np.arange(len(used))
    out_points, out_tri = points[used], index[tri]
    note, left = "", 0.0
    if not rounds:
        preserve = ()
    elif preserve and not _closed(original_tri):
        note, preserve = "the mesh is not closed", ()
    elif preserve:
        try:
            out_points, left = match_properties(out_points, out_tri, original_points,
                                                original_tri, preserve)
        except ValueError as error:
            note, preserve = str(error), ()
    return Simplification(out_points, out_tri, before, rounds, worst, preserve, left, note)


#: Properties that :func:`match_properties` can keep exactly.
PRESERVABLE = ("volume", "centroid", "inertia")
#: The correction is refused if it would move a vertex by more than this
#: fraction of the particle size (the cube root of its volume).
MAX_CORRECTION = 0.05
#: The correction is refused if a relative error larger than this is left.
MAX_RESIDUAL = 1e-4


def check_preserve(preserve) -> tuple:
    """The properties to keep, in the order of :data:`PRESERVABLE`; ValueError if unknown."""
    if isinstance(preserve, str):
        preserve = (preserve,)
    names = tuple(preserve or ())
    unknown = [name for name in names if name not in PRESERVABLE]
    if unknown:
        raise ValueError(f"preserve takes any of {', '.join(PRESERVABLE)}; "
                         f"not {', '.join(map(str, unknown))}")
    return tuple(name for name in PRESERVABLE if name in names)


def mesh_moments(nodes: ArrayLike, faces: ArrayLike) -> tuple[float, np.ndarray, np.ndarray]:
    """Volume, centroid and second-moment tensor about the centroid of a closed mesh.

    The tensor is C = ∫ (x - c)(x - c)^T dV (unit density); the inertia
    tensor is trace(C) I - C. Exact for a closed, consistently oriented
    triangle mesh (sums over the tetrahedra between each face and a point);
    the volume and C are negative for a mesh oriented inwards.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates.
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.

    Returns
    -------
    volume : float
    centroid : (3,) ndarray of float
    second_moment : (3, 3) ndarray of float
        C about the centroid.

    Raises
    ------
    ValueError
        If the mesh encloses no volume.
    """
    points = np.asarray(nodes, dtype=float)
    tri = np.asarray(faces, dtype=np.intp)
    origin = points.mean(axis=0)
    a, b, c = (points[tri[:, i]] - origin for i in range(3))
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    volume = float(vol.sum())
    if not np.isfinite(volume) or volume == 0:
        raise ValueError("the mesh encloses no volume")
    s = a + b + c
    first = (vol[:, None] * s).sum(axis=0) / 4.0
    second = (np.einsum("n,ni,nj->ij", vol, s, s) + np.einsum("n,ni,nj->ij", vol, a, a)
              + np.einsum("n,ni,nj->ij", vol, b, b) + np.einsum("n,ni,nj->ij", vol, c, c)) / 20.0
    centroid = first / volume
    return volume, origin + centroid, second - volume * np.outer(centroid, centroid)


def _vertex_normals(points, tri):
    cross = _normals(points, tri)
    normal = np.zeros_like(points)
    for corner in range(3):
        np.add.at(normal, tri[:, corner], cross)
    length = np.linalg.norm(normal, axis=1)
    return np.divide(normal, length[:, None], out=np.zeros_like(normal),
                     where=length[:, None] > 0)


_UPPER = np.triu_indices(3)


def match_properties(nodes: ArrayLike, faces: ArrayLike, reference_nodes: ArrayLike,
                     reference_faces: ArrayLike, preserve=PRESERVABLE, *,
                     tolerance: float = 1e-10, max_iterations: int = 20
                     ) -> tuple[np.ndarray, float]:
    """Move the vertices of a closed mesh so that it has the volume, centroid
    and/or inertia of a reference mesh.

    Each vertex moves along its normal by w(x) = a + g.(x - c) + (x - c)^T B (x - c),
    a polynomial of degree 0, 1 and 2 in position for the volume, the centroid
    and the inertia tensor about the centroid (1, 3 and 6 coefficients, only
    those of the properties asked for). The coefficients are found by Newton
    iterations on the exact moments of the mesh. The surface moves smoothly and
    little: by about the error of the reduction.

    Volume together with inertia cannot be matched exactly on an ellipsoid or
    a sphere: there, any displacement along the normals changes the two in
    a fixed ratio. The error is then reduced as far as possible (typically
    by two to three orders of magnitude) and the rest is returned.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertices of the closed mesh to correct.
    faces : (M, 3) array_like of int
        Its triangles.
    reference_nodes, reference_faces : array_like
        The closed mesh whose properties are matched.
    preserve : iterable of str, default ("volume", "centroid", "inertia")
        Any of ``"volume"``, ``"centroid"`` and ``"inertia"``.
    tolerance : float, default 1e-10
        Relative error at which the Newton iterations stop.
    max_iterations : int, default 20
        Most Newton iterations.

    Returns
    -------
    nodes : (N, 3) ndarray of float
        The moved vertices (the faces are unchanged).
    residual : float
        The relative error left: the largest of the volume error over the
        volume, the centroid shift over the particle size (cube root of the
        volume) and the error of the second-moment tensor over volume times size
        squared; 0 means exact (round-off: about 1e-12).

    Raises
    ------
    ValueError
        If a mesh is not closed, if the correction would move a vertex by more
        than :data:`MAX_CORRECTION` times the particle size, or if a relative
        error above :data:`MAX_RESIDUAL` is left (the reduction changed the shape
        too much to be corrected).
    """
    preserve = check_preserve(preserve)
    points = np.array(nodes, dtype=float)
    tri = np.asarray(faces, dtype=np.intp)
    if not preserve:
        return points, 0.0
    volume0, centroid0, second0 = mesh_moments(reference_nodes, reference_faces)
    size = abs(volume0) ** (1.0 / 3.0)

    def residual(p):
        volume, centroid, second = mesh_moments(p, tri)
        parts = []
        if "volume" in preserve:
            parts.append([(volume - volume0) / volume0])
        if "centroid" in preserve:
            parts.append((centroid - centroid0) / size)
        if "inertia" in preserve:
            parts.append((second - second0)[_UPPER] / (abs(volume0) * size * size))
        return np.concatenate(parts)

    def modes(p):
        normal = _vertex_normals(p, tri)
        xi = (p - centroid0) / size
        columns = []
        if "volume" in preserve:
            columns.append(np.ones(len(p)))
        if "centroid" in preserve:
            columns.extend(xi.T)
        if "inertia" in preserve:
            columns.extend(xi[:, i] * xi[:, j] for i, j in zip(*_UPPER))
        return [size * w[:, None] * normal for w in columns]

    start = points.copy()
    r = residual(points)
    best, best_r = points, np.abs(r).max()
    step = 1e-6
    for _ in range(max_iterations):
        if best_r <= tolerance:
            break
        basis = modes(points)
        jacobian = np.stack([(residual(points + step * m) - r) / step for m in basis], axis=1)
        coefficients = np.linalg.lstsq(jacobian, -r, rcond=1e-8)[0]
        points = points + sum(k * m for k, m in zip(coefficients, basis))
        r = residual(points)
        if np.abs(r).max() < 0.9 * best_r:
            best, best_r = points, np.abs(r).max()
        elif np.abs(r).max() >= best_r:
            break  # no further progress (e.g. volume and inertia tied, as on an ellipsoid)
    moved = float(np.linalg.norm(best - start, axis=1).max())
    if moved > MAX_CORRECTION * size:
        raise ValueError(f"matching the {', '.join(preserve)} would move the surface by "
                         f"{moved / size:.1%} of the particle size")
    if best_r > MAX_RESIDUAL:
        raise ValueError(f"the {', '.join(preserve)} could not be matched (a relative error "
                         f"of {best_r:.1e} is left)")
    return best, float(best_r)
