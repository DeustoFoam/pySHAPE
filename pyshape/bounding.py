"""Bounding boxes and spheres used to estimate the principal particle dimensions.

The box methods mirror the ``options.Auxiliary_Geometries.OBB`` choices of the
original MATLAB SHAPE, plus SHAPE's axis-aligned box (AABB):

``pca``
    Box aligned with the principal directions of the vertex covariance
    (SHAPE's ``PCA_points`` with ``Surface_points``). NumPy only. The
    directions are not unique when the covariance is isotropic or has repeated
    eigenvalues (e.g. cubes, regular tetrahedra/octahedra/icosahedra), in which
    case the box, and every index derived from it, depends on mesh orientation.

``min_volume``
    Minimum-volume box over a rotation-invariant set of candidate orientations
    derived from the convex hull (SHAPE's ``minVolume``, which uses the
    hull-based search of J. Korsawe's ``minboundbox``): one box axis is
    either normal to a hull facet or parallel to a hull edge, and the two
    remaining axes are found exactly with a two-dimensional minimum-area
    rectangle (rotating calipers); for small hulls, axes normal to pairs of
    hull edges are tested too. The best candidates are then refined by a local
    Nelder-Mead search over the box axis, each step again using the exact
    rectangle search. This recovers the exact box of polyhedra such as the
    Platonic solids but, like ``minboundbox``, it does not prove global
    optimality for arbitrary point sets. Requires SciPy.

``min_surface_area`` and ``min_sum_edges``
    The same search, minimising the surface area 2(SI + SL + IL) or the sum
    of the edge lengths S + I + L of the box instead of its volume (SHAPE's
    ``minSurfaceArea`` and ``minSumEdges``). For a fixed box axis, the best
    rectangle around the shadow of the hull is found among the orientations
    flush with a silhouette edge (exact for the perimeter) and, for the
    surface area, refined over the angle next to the best one. Requires SciPy.

``aabb``
    Box aligned with the coordinate axes of the file (SHAPE's AABB). It is
    not a property of the particle: it changes when the particle is rotated.
    It suits particles that are already aligned (e.g. scanned in a fixed
    holder) and comparisons. NumPy only.

:func:`min_bounding_sphere` gives the smallest sphere that encloses the
vertices (SHAPE's ``Minimal_bounding_sphere``), with Welzl's algorithm.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
from numpy.typing import ArrayLike

# Box methods; AXES_METHODS also lists the ellipsoid methods of pyshape.ellipsoid.
BOX_METHODS = ("pca", "min_volume", "min_surface_area", "min_sum_edges", "aabb")
AXES_METHODS = (*BOX_METHODS, "inertia_ellipsoid", "fitted_ellipsoid", "geometric_ellipsoid")
# Quantity minimised by each minimal-box method.
MINIMAL_BOX_OBJECTIVES = {"min_volume": "volume", "min_surface_area": "surface_area",
                          "min_sum_edges": "sum_edges"}
# Hulls with at most this many distinct edge directions also test the axes
# perpendicular to every pair of edges (at most ~45,000 extra candidates).
MAX_EDGE_PAIR_DIRECTIONS = 300
# Number of best discrete candidates refined by a local (Nelder-Mead) search.
REFINEMENT_STARTS = 10


class OrientedBox(NamedTuple):
    """Box edge lengths sorted as short, intermediate, long, with directions.

    The box moves with the particle; nothing depends on the coordinate origin.

    Attributes
    ----------
    short, intermediate, long : float
        Edge lengths S <= I <= L, in the units of the vertices.
    directions : (3, 3) ndarray of float
        Rows are unit vectors parallel to the S, I and L edges.
    center : (3,) ndarray of float
        Centre of the box in the coordinates of the mesh: the midpoint of the
        vertex extents along the three directions.
    """

    short: float
    intermediate: float
    long: float
    directions: np.ndarray
    center: np.ndarray

    @property
    def volume(self) -> float:
        return float(self.short * self.intermediate * self.long)

    @property
    def surface_area(self) -> float:
        """Surface area 2(SI + SL + IL) of the box."""
        s, i, l = self.short, self.intermediate, self.long
        return float(2.0 * (s * i + s * l + i * l))

    @property
    def sum_edges(self) -> float:
        """S + I + L (a quarter of the total length of the twelve edges)."""
        return float(self.short + self.intermediate + self.long)


class Sphere(NamedTuple):
    """Sphere with ``center`` (in the coordinates of the mesh) and ``radius``.

    Attributes
    ----------
    center : (3,) ndarray of float
        Centre, in the coordinates of the mesh.
    radius : float
        Radius, in the units of the mesh.
    """

    center: np.ndarray
    radius: float

    @property
    def diameter(self) -> float:
        return 2.0 * self.radius


def _sorted_box(spans: np.ndarray, directions: np.ndarray, center: np.ndarray) -> OrientedBox:
    order = np.argsort(spans, kind="stable")
    s, i, l = (float(spans[k]) for k in order)
    return OrientedBox(s, i, l, np.asarray(directions)[order], center)


def pca_box(nodes: ArrayLike) -> OrientedBox:
    """Bounding box aligned with the principal directions of the vertices.

    The directions are not unique when the covariance of the vertices has
    repeated eigenvalues (e.g. cubes, regular tetrahedra): the box then depends
    on the orientation of the mesh. NumPy only.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.
    """
    points = np.asarray(nodes, dtype=float)
    mean = points.mean(axis=0)
    centered = points - mean
    directions = np.linalg.svd(centered, full_matrices=False)[2]
    projected = centered @ directions.T
    lo, hi = projected.min(axis=0), projected.max(axis=0)
    center = mean + ((lo + hi) / 2) @ directions
    return _sorted_box(hi - lo, directions, center)


def aabb_box(nodes: ArrayLike) -> OrientedBox:
    """Box aligned with the coordinate axes (depends on the orientation of the particle).

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box. The directions are coordinate axes.
    """
    points = np.asarray(nodes, dtype=float)
    lo, hi = points.min(axis=0), points.max(axis=0)
    return _sorted_box(hi - lo, np.eye(3), (lo + hi) / 2)


def _perpendicular_bases(axes: np.ndarray) -> np.ndarray:
    """Return (N, 3, 2) arrays whose columns u, v complete each unit axis."""
    helpers = np.eye(3)[np.argmin(np.abs(axes), axis=1)]
    u = np.cross(axes, helpers)
    u /= np.linalg.norm(u, axis=1)[:, None]
    return np.stack((u, np.cross(axes, u)), axis=2)


def _canonical_directions(vectors: np.ndarray) -> np.ndarray:
    """Unit vectors with a sign convention, duplicates (within 1e-10) removed."""
    norms = np.linalg.norm(vectors, axis=1)
    vectors = vectors[norms > 0] / norms[norms > 0, None]
    pivot = np.argmax(np.abs(vectors) > 1e-12, axis=1)
    signs = np.sign(vectors[np.arange(len(vectors)), pivot])
    vectors = vectors * signs[:, None]
    _, unique = np.unique(np.round(vectors, 10), axis=0, return_index=True)
    return vectors[np.sort(unique)]


def min_volume_box(nodes: ArrayLike) -> OrientedBox:
    """Minimum-volume oriented bounding box from convex-hull candidates.

    See the module docstring for the search strategy and its guarantees.
    Raises ``ValueError`` when the points do not span three dimensions.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.

    Raises
    ------
    ValueError
        When the points do not span three dimensions.
    ImportError
        If SciPy is not installed (``pyshape-particles[analysis]``).
    """
    return minimal_box(nodes, "volume")


def min_surface_area_box(nodes: ArrayLike) -> OrientedBox:
    """Oriented bounding box of minimum surface area (SHAPE's ``minSurfaceArea``).

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.

    Raises
    ------
    ValueError
        When the points do not span three dimensions.
    ImportError
        If SciPy is not installed (``pyshape-particles[analysis]``).
    """
    return minimal_box(nodes, "surface_area")


def min_sum_edges_box(nodes: ArrayLike) -> OrientedBox:
    """Oriented bounding box of minimum S + I + L (SHAPE's ``minSumEdges``).

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.

    Raises
    ------
    ValueError
        When the points do not span three dimensions.
    ImportError
        If SciPy is not installed (``pyshape-particles[analysis]``).
    """
    return minimal_box(nodes, "sum_edges")


def _box_measure(objective: str, a, b, h):
    """Volume, surface area or S + I + L of boxes with cross-section a x b and height h."""
    if objective == "volume":
        return a * b * h
    if objective == "surface_area":
        return 2.0 * (a * b + h * (a + b))
    return a + b + h


def minimal_box(nodes: ArrayLike, objective: str = "volume") -> OrientedBox:
    """Oriented bounding box minimising ``objective``: volume, surface_area or sum_edges.

    See the module docstring for the search strategy and its guarantees.
    Raises ``ValueError`` when the points do not span three dimensions.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).
    objective : {"volume", "surface_area", "sum_edges"}, default "volume"
        What the box minimises: S I L, 2 (S I + S L + I L) or S + I + L.

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.

    Raises
    ------
    ValueError
        For an unknown ``objective``, coincident points, or points that do not
        span three dimensions.
    ImportError
        If SciPy is not installed (``pyshape-particles[analysis]``).
    """
    from scipy.spatial import ConvexHull, QhullError

    if objective not in ("volume", "surface_area", "sum_edges"):
        raise ValueError("objective must be 'volume', 'surface_area' or 'sum_edges'")

    points = np.asarray(nodes, dtype=float)
    origin = points.mean(axis=0)
    scale = float(np.ptp(points, axis=0).max())
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Cannot construct a bounding box for coincident points")
    try:
        hull = ConvexHull((points - origin) / scale)
    except QhullError as exc:
        raise ValueError("Cannot construct a three-dimensional convex hull") from exc

    # Work only with hull vertices, renumbered 0..m-1.
    vertex_ids = hull.vertices
    hull_points = hull.points[vertex_ids]
    remap = np.full(len(hull.points), -1, dtype=np.intp)
    remap[vertex_ids] = np.arange(len(vertex_ids))
    simplices = remap[hull.simplices]
    normals = hull.equations[:, :3]

    # Facet adjacency across each hull edge: neighbors[i, j] is opposite vertex j.
    facet_a = np.repeat(np.arange(len(simplices)), 3)
    facet_b = hull.neighbors.ravel()
    keep = facet_a < facet_b
    corner = np.tile(np.arange(3), len(simplices))
    edge_v0 = simplices[facet_a, (corner + 1) % 3][keep]
    edge_v1 = simplices[facet_a, (corner + 2) % 3][keep]
    facet_a, facet_b = facet_a[keep], facet_b[keep]

    edge_directions = _canonical_directions(hull_points[edge_v1] - hull_points[edge_v0])
    candidate_sets = [normals, edge_directions]
    if len(edge_directions) <= MAX_EDGE_PAIR_DIRECTIONS:
        # Axes perpendicular to two hull edges (O'Rourke's condition for two
        # adjacent box faces flush with hull edges), e.g. the cube enclosing a
        # regular tetrahedron. Affordable for polyhedral hulls only.
        first, second = np.triu_indices(len(edge_directions), k=1)
        candidate_sets.append(np.cross(edge_directions[first], edge_directions[second]))
    candidates = _canonical_directions(np.vstack(candidate_sets))

    # Exact lower bound for each candidate axis from the height h and the shadow
    # area A: any rectangle a x b enclosing the shadow has ab >= A and
    # a + b >= 2 sqrt(ab) >= 2 sqrt(A). Candidates are evaluated in increasing
    # bound order and the search stops when the bound exceeds the best value
    # found, without changing the result.
    corners = hull_points[simplices]
    facet_areas = 0.5 * np.linalg.norm(
        np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1
    )
    heights = np.empty(len(candidates))
    bounds = np.empty(len(candidates))
    for start in range(0, len(candidates), 256):
        chunk = candidates[start:start + 256].T
        projected = hull_points @ chunk
        heights[start:start + 256] = projected.max(axis=0) - projected.min(axis=0)
        shadows = 0.5 * (facet_areas @ np.abs(normals @ chunk))
        side = np.sqrt(shadows)
        bounds[start:start + 256] = _box_measure(objective, side, side,
                                                 heights[start:start + 256])
    bases = _perpendicular_bases(candidates)
    edge_vectors = hull_points[edge_v1] - hull_points[edge_v0]
    on_outline = np.zeros(len(hull_points), dtype=bool)
    eps = 1e-12
    from scipy.optimize import minimize, minimize_scalar

    def evaluate(axis: np.ndarray, basis: np.ndarray, height: float, refine: bool = False):
        """Smallest box measure and its axes for a given box axis."""
        # The shadow boundary is the projection of the silhouette: hull edges
        # whose two facets are not strictly on the same side of the plane
        # perpendicular to the axis. Its edge directions are the only
        # orientations a minimum-area enclosing rectangle needs to test
        # (zero-length projected edges only add a harmless extra angle).
        side = normals @ axis
        code = (side > eps).astype(np.int8) - (side < -eps).astype(np.int8)
        silhouette = np.flatnonzero(code[facet_a] * code[facet_b] <= 0)
        if not len(silhouette) or height <= 0:
            return np.inf, None
        on_outline[:] = False
        on_outline[edge_v0[silhouette]] = True
        on_outline[edge_v1[silhouette]] = True
        planar = hull_points[on_outline] @ basis
        steps = edge_vectors[silhouette] @ basis
        angles = np.unique(np.mod(np.arctan2(steps[:, 1], steps[:, 0]), np.pi / 2))
        cos, sin = np.cos(angles)[:, None], np.sin(angles)[:, None]
        x = cos * planar[:, 0] + sin * planar[:, 1]
        y = cos * planar[:, 1] - sin * planar[:, 0]
        measures = _box_measure(objective, x.max(axis=1) - x.min(axis=1),
                                y.max(axis=1) - y.min(axis=1), height)
        k = int(np.argmin(measures))
        best_measure, best_angle = float(measures[k]), float(angles[k])
        if refine and objective == "surface_area" and len(angles) > 1:
            # The area ab and the perimeter a + b are smallest flush with an
            # edge, but their sum ab + h(a + b) need not be: for the final box,
            # refine the angle on both sides of the best candidate.
            def measure(angle):
                c, s = np.cos(angle), np.sin(angle)
                xx = c * planar[:, 0] + s * planar[:, 1]
                yy = c * planar[:, 1] - s * planar[:, 0]
                return float(_box_measure(objective, np.ptp(xx), np.ptp(yy), height))

            n = len(angles)
            left = angles[k - 1] - (np.pi / 2 if k == 0 else 0.0)
            right = angles[(k + 1) % n] + (np.pi / 2 if k + 1 == n else 0.0)
            for lo, hi in ((left, angles[k]), (angles[k], right)):
                if hi - lo > 1e-12:
                    found = minimize_scalar(measure, bounds=(lo, hi), method="bounded",
                                            options={"xatol": 1e-12})
                    if found.fun < best_measure:
                        best_measure, best_angle = float(found.fun), float(found.x)
        c, s = np.cos(best_angle), np.sin(best_angle)
        u, v = basis[:, 0], basis[:, 1]
        return best_measure, np.array([c * u + s * v, c * v - s * u, axis])

    best_volume = np.inf
    best = None
    evaluated: list[tuple[float, int]] = []
    for index in np.argsort(bounds, kind="stable"):
        if bounds[index] >= best_volume * (1 + 1e-12):
            break
        volume, directions = evaluate(candidates[index], bases[index], heights[index])
        evaluated.append((volume, int(index)))
        if volume < best_volume:
            best_volume, best = volume, directions
    if best is None:
        raise ValueError("Cannot construct a three-dimensional bounding box")

    # Local refinement: Nelder-Mead over the box axis (two tangent-plane
    # coordinates) from the best discrete candidates. Every evaluation is the
    # rectangle search above, so the result can only improve. The optimum for
    # the surface area or the edge sum need not have a face flush with the
    # hull, so the axes of the minimum-volume box are used as starts too.
    starts = [(candidates[index], bases[index])
              for _, index in sorted(evaluated)[:REFINEMENT_STARTS]]
    if objective != "volume":
        starts += [(axis, _perpendicular_bases(axis[None])[0])
                   for axis in minimal_box(points, "volume").directions]

    def refined(step, axis, basis):
        trial = axis + basis @ step
        trial = trial / np.linalg.norm(trial)
        projected = hull_points @ trial
        return evaluate(trial, _perpendicular_bases(trial[None])[0],
                        float(projected.max() - projected.min()))

    for axis, basis in starts:
        result = minimize(lambda step: refined(step, axis, basis)[0], np.zeros(2),
                          method="Nelder-Mead",
                          options={"initial_simplex": [[0, 0], [0.02, 0], [0, 0.02]],
                                   "xatol": 1e-10, "fatol": 1e-15 * best_volume,
                                   "maxiter": 400})
        volume, directions = refined(result.x, axis, basis)
        if volume < best_volume * (1 - 1e-12):
            best_volume, best = volume, directions

    if objective == "surface_area":
        axis = best[2]
        projected = hull_points @ axis
        volume, directions = evaluate(axis, _perpendicular_bases(axis[None])[0],
                                      float(projected.max() - projected.min()), refine=True)
        if volume < best_volume:
            best_volume, best = volume, directions
    directions = best
    projected = (points - origin) @ directions.T
    lo, hi = projected.min(axis=0), projected.max(axis=0)
    center = origin + ((lo + hi) / 2) @ directions
    return _sorted_box(hi - lo, directions, center)


def oriented_box(nodes: ArrayLike, method: str = "pca") -> OrientedBox:
    """Dispatch to :func:`pca_box`, :func:`minimal_box` or :func:`aabb_box`.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).
    method : str, default "pca"
        ``"pca"``, ``"min_volume"``, ``"min_surface_area"``, ``"min_sum_edges"``
        or ``"aabb"`` (the box methods of :data:`pyshape.AXES_METHODS`).

    Returns
    -------
    OrientedBox
        Edge lengths S <= I <= L, their directions and the centre of the box.

    Raises
    ------
    ValueError
        For an unknown ``method``, or as the chosen function raises.
    """
    if method == "pca":
        return pca_box(nodes)
    if method == "aabb":
        return aabb_box(nodes)
    if method in MINIMAL_BOX_OBJECTIVES:
        return minimal_box(nodes, MINIMAL_BOX_OBJECTIVES[method])
    raise ValueError(f"Unknown axes method '{method}' for a box. Choose one of: {', '.join(BOX_METHODS)}")


def _sphere_through(points: np.ndarray) -> tuple[np.ndarray, float]:
    """Smallest sphere with 1 to 4 points on its surface (circumsphere in their affine hull)."""
    first = points[0]
    if len(points) == 1:
        return first.copy(), 0.0
    edges = points[1:] - first
    # Centre = first + edges^T t, with |c - p_k|^2 equal for all k: (2 E E^T) t = |E|^2 row-wise.
    gram = 2.0 * edges @ edges.T
    rhs = (edges * edges).sum(axis=1)
    t = np.linalg.lstsq(gram, rhs, rcond=None)[0]
    center = first + edges.T @ t
    return center, float(np.linalg.norm(points - center, axis=1).max())


def min_bounding_sphere(nodes: ArrayLike, *, seed: int = 0) -> Sphere:
    """Smallest sphere enclosing the vertices (Welzl's algorithm, move-to-front form).

    Only the vertices of the convex hull are used when SciPy is installed. The
    result is unique; ``seed`` only fixes the (random) order of the points,
    which sets the expected linear running time.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (only the vertices are used, not the faces).
    seed : int, default 0
        Seed of the random order of the points (does not change the result).

    Returns
    -------
    Sphere
        Centre and radius; the bounding-sphere diameter is ``2 * radius``.

    Raises
    ------
    ValueError
        If ``nodes`` is not a non-empty (N, 3) array.
    """
    points = np.asarray(nodes, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not len(points):
        raise ValueError("nodes must be a non-empty (N, 3) array")
    origin = points.mean(axis=0)
    points = np.unique(points - origin, axis=0)
    try:
        from scipy.spatial import ConvexHull, QhullError
        try:
            points = points[ConvexHull(points).vertices]
        except QhullError:
            pass  # flat or degenerate: use every point
    except ModuleNotFoundError:
        pass
    points = points[np.random.default_rng(seed).permutation(len(points))]
    scale = float(np.abs(points).max()) or 1.0
    tol = 1e-12 * scale

    def outside(p, center, radius):
        return np.linalg.norm(p - center) > radius + tol

    center, radius = _sphere_through(points[:1])
    for i in range(1, len(points)):
        if not outside(points[i], center, radius):
            continue
        center, radius = _sphere_through(points[[i]])
        for j in range(i):
            if not outside(points[j], center, radius):
                continue
            center, radius = _sphere_through(points[[i, j]])
            for k in range(j):
                if not outside(points[k], center, radius):
                    continue
                center, radius = _sphere_through(points[[i, j, k]])
                for m in range(k):
                    if outside(points[m], center, radius):
                        center, radius = _sphere_through(points[[i, j, k, m]])
    return Sphere(center + origin, radius)
