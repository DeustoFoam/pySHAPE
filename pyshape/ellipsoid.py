"""Principal dimensions from an equivalent ellipsoid (issue #6).

Two ellipsoids give the short, intermediate and long dimensions S, I, L as
full axis lengths (twice the semi-axes c <= b <= a):

``inertia_ellipsoid``
    The uniform ellipsoid with the same principal moments of inertia as the
    particle, for the particle's volume V. With I1 <= I2 <= I3 (unit density),
    a^2 = 5 (I2 + I3 - I1) / (2 V), b^2 = 5 (I1 + I3 - I2) / (2 V) and
    c^2 = 5 (I1 + I2 - I3) / (2 V), along the principal directions of inertia.
    It needs a closed surface, no fitting and no extra dependency. It is
    unique, rotation-invariant and insensitive to vertex density. Its volume
    4/3 pi a b c is in general not V, and its axes are not enclosing
    dimensions: they differ from box dimensions by a shape-dependent factor
    (for a cuboid, sqrt(5/3) ~ 1.29 times the sides).

``fitted_ellipsoid``
    Least-squares fit of a quadric
    A x^2 + B y^2 + C z^2 + 2D xy + 2E xz + 2F yz + 2G x + 2H y + 2I z + J = 0
    to the surface vertices, with the constraint A + B + C = 3, as in the
    ``ellipsoid_fit`` routine (Y. Petrov, 2015) used by SHAPE
    (Angelidakis et al., Comput. Phys. Commun. 265 (2021) 107983). Unlike that
    routine, the vertices are weighted by their share of the surface area by
    default (one third of the area of each adjacent triangle), so that the fit
    does not depend on how vertices are distributed, and the fitted quadric
    is checked: if it is not an ellipsoid, a ``ValueError`` is raised instead
    of returning signed radii. ``weighting="none"`` uses unweighted vertices,
    as SHAPE does. The fit is invariant to rotation and translation. This
    algebraic fit is fast and reproduces SHAPE, but on angular, elongated or
    flat particles it can exaggerate the flatness and elongation or return a
    hyperboloid (then S, I, L are unavailable).

``geometric_ellipsoid``
    Least-squares fit of the ellipsoid itself (centre, orientation and three
    positive semi-axes), so the result is always an ellipsoid. It minimises
    the area-weighted mean square distance from the surface to the ellipsoid,
    measured along the line through the centre of the ellipsoid (radial
    distance, a standard approximation of the shortest distance). The surface
    is sampled with points spread evenly over every triangle, not only at the
    vertices, so the result hardly depends on how the surface is meshed: a
    cuboid of 8 vertices and a finely meshed one give the same ellipsoid. It
    needs SciPy (``scipy.optimize.least_squares``), starts from the principal
    directions of the surface, and keeps the semi-axes between 1e-6 and 2
    times the largest distance from the surface centroid; if a semi-axis
    reaches a limit, or the solver does not converge, a ``ValueError`` is
    raised.

The ellipsoids are placed with the particle, never at the coordinate origin:
the inertia-equivalent ellipsoid is centred on the barycentre (volume
centroid) and the fitted ellipsoids on their fitted centre, which is not
constrained to the barycentre. ``Ellipsoid.center`` gives the centre;
S, I, L do not depend on it or on the position of the particle.

In :func:`pyshape.compute_metrics` (``axes="inertia_ellipsoid"``,
``"fitted_ellipsoid"`` or ``"geometric_ellipsoid"``), they use the outer surface when cavities are kept
(``cavities="keep"``): the envelope's volume and inertia, or its surface.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
from numpy.typing import ArrayLike

ELLIPSOID_METHODS = ("inertia_ellipsoid", "fitted_ellipsoid", "geometric_ellipsoid")
# Algebraic fit: largest semi-axis accepted, in units of the largest distance from
# the centroid of the points to a point. Fits exaggerate elongated particles up to
# about 8 (a 20 x 2 x 1 box); degenerate ones (nearly a cylinder) reach millions.
MAX_FIT_REACH = 10.0
# Geometric fit: sample spacing and merging cell, as fractions of the particle
# size, and the most sub-triangles per edge of a triangle.
SAMPLES_PER_SIZE = 48
MAX_TRIANGLE_SPLIT = 64
# Stop when the gradient of the mean square distance (in units of the particle's
# r.m.s. radius) is below this: with two equal semi-axes the rotation about the
# third is free, and the other tests would let the solver drift along it.
GRADIENT_TOLERANCE = 1e-7


class Ellipsoid(NamedTuple):
    """Semi-axes ``a >= b >= c`` with unit ``directions`` (rows: S, I, L) and ``center``.

    The full axes are the properties ``short`` (S = 2c), ``intermediate``
    (I = 2b) and ``long`` (L = 2a); ``volume`` is 4/3 pi a b c.

    Attributes
    ----------
    a, b, c : float
        Semi-axes, a >= b >= c, in the units of the mesh.
    directions : (3, 3) ndarray of float
        Rows are unit vectors along the S, I and L axes (c, b, a).
    center : (3,) ndarray of float
        In the coordinates of the mesh: the barycentre for
        :func:`inertia_ellipsoid`, the fitted centre for :func:`fitted_ellipsoid`
        and :func:`geometric_ellipsoid`.
    """

    a: float
    b: float
    c: float
    directions: np.ndarray
    center: np.ndarray

    @property
    def short(self) -> float:
        """S = 2c."""
        return 2.0 * self.c

    @property
    def intermediate(self) -> float:
        """I = 2b."""
        return 2.0 * self.b

    @property
    def long(self) -> float:
        """L = 2a."""
        return 2.0 * self.a

    @property
    def volume(self) -> float:
        """Volume 4/3 pi a b c of the ellipsoid (not, in general, the particle's)."""
        return float(4.0 / 3.0 * np.pi * self.a * self.b * self.c)


def _sorted(semi_axes: np.ndarray, directions: np.ndarray, center: np.ndarray) -> Ellipsoid:
    """Order semi-axes so that a >= b >= c; ``directions`` columns match ``semi_axes``."""
    order = np.argsort(semi_axes, kind="stable")  # c, b, a
    c, b, a = (float(semi_axes[k]) for k in order)
    return Ellipsoid(a, b, c, np.asarray(directions).T[order], np.asarray(center, dtype=float))


def inertia_ellipsoid_from_moments(
    volume: float, moments: ArrayLike, axes: ArrayLike, centroid: ArrayLike,
) -> Ellipsoid:
    """Inertia-equivalent ellipsoid from volume, principal moments and their axes.

    ``moments`` are the unit-density principal moments I1 <= I2 <= I3 and
    ``axes`` the matching unit eigenvectors as columns, as returned by
    :func:`pyshape.closed_surface_inertia_tensor`.
    """
    if not volume > 0:
        raise ValueError("the inertia-equivalent ellipsoid needs a positive volume")
    i1, i2, i3 = (float(m) for m in moments)
    squares = 5.0 / (2.0 * volume) * np.array([i2 + i3 - i1, i1 + i3 - i2, i1 + i2 - i3])
    scale = max(float(np.max(np.abs(squares))), np.finfo(float).tiny)
    if np.any(squares <= -1e-12 * scale):
        raise ValueError("principal moments violate the triangle inequality")
    semi_axes = np.sqrt(np.clip(squares, 0.0, None))
    return _sorted(semi_axes, np.asarray(axes, dtype=float), centroid)


def inertia_ellipsoid(nodes: ArrayLike, faces: ArrayLike) -> Ellipsoid:
    """Inertia-equivalent ellipsoid of the solid bounded by a closed, outward-oriented surface.

    Use :func:`pyshape.prepare_mesh` first for meshes whose shells may be
    reversed or overlapping.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates.
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.

    Returns
    -------
    Ellipsoid
        The uniform ellipsoid with the volume and principal moments of inertia of
        the solid, centred on its barycentre.

    Raises
    ------
    ValueError
        If the enclosed volume is zero, negative or not finite, or the principal
        moments violate the triangle inequality.
    """
    from .geometry import closed_surface_inertia_tensor

    points = np.asarray(nodes, dtype=float)
    indices = np.asarray(faces, dtype=int)
    origin = points.mean(axis=0)
    tri = points[indices] - origin
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
    volume = float(signed.sum())
    if not np.isfinite(volume) or volume <= 0:
        raise ValueError("mesh has zero, negative or non-finite enclosed volume")
    centroid = origin + (signed[:, None] * tri.sum(axis=1) / 4.0).sum(axis=0) / volume
    _, moments, axes = closed_surface_inertia_tensor(points, indices, centroid)
    return inertia_ellipsoid_from_moments(volume, moments, axes, centroid)


def vertex_areas(nodes: ArrayLike, faces: ArrayLike) -> np.ndarray:
    """Surface area attributed to each vertex: one third of each adjacent triangle."""
    points = np.asarray(nodes, dtype=float)
    indices = np.asarray(faces, dtype=int)
    tri = points[indices]
    areas = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    weights = np.zeros(len(points))
    np.add.at(weights, indices.ravel(), np.repeat(areas / 3.0, 3))
    return weights


def fit_ellipsoid(points: ArrayLike, weights: ArrayLike | None = None) -> Ellipsoid:
    """Weighted algebraic least-squares ellipsoid through ``points`` (constraint A + B + C = 3).

    Raises ``ValueError`` if the points do not determine a quadric (e.g. fewer
    than nine points in general position, or coplanar points), if the fitted
    quadric is not an ellipsoid, or if it is a degenerate one: a semi-axis
    longer than 10 times, or a centre farther than once, the largest distance
    from the centroid of the points to a point (e.g. a coarse cylinder, whose
    fit is nearly a cylinder).
    """
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError("points must be an (N, 3) array")
    w = np.ones(len(p)) if weights is None else np.asarray(weights, dtype=float)
    if w.shape != (len(p),) or np.any(w < 0) or not np.isfinite(w).all():
        raise ValueError("weights must be finite, non-negative and one per point")
    keep = w > 0
    p, w = p[keep], w[keep]
    if len(p) < 9:
        raise ValueError("an ellipsoid fit needs at least nine points with positive weight")
    # The fit is invariant to translation, rotation and uniform scaling; normalise
    # for conditioning and transform back.
    shift = (w[:, None] * p).sum(axis=0) / w.sum()
    q = p - shift
    scale = float(np.sqrt((w * (q ** 2).sum(axis=1)).sum() / w.sum()))
    if not scale > 0:
        raise ValueError("points are all at the same location")
    x, y, z = (q / scale).T
    design = np.column_stack([
        x * x + y * y - 2 * z * z, x * x + z * z - 2 * y * y,
        2 * x * y, 2 * x * z, 2 * y * z, 2 * x, 2 * y, 2 * z, np.ones_like(x),
    ])
    target = x * x + y * y + z * z
    root = np.sqrt(w / w.sum())
    u, _, rank, singular = np.linalg.lstsq(design * root[:, None], target * root, rcond=None)
    if rank < design.shape[1] or singular[-1] <= 1e-10 * singular[0]:
        raise ValueError("the points do not determine a quadric (too few or degenerate points)")
    v = np.empty(10)
    v[0] = u[0] + u[1] - 1
    v[1] = u[0] - 2 * u[1] - 1
    v[2] = u[1] - 2 * u[0] - 1
    v[3:] = u[2:]
    quadric = np.array([
        [v[0], v[3], v[4], v[6]],
        [v[3], v[1], v[5], v[7]],
        [v[4], v[5], v[2], v[8]],
        [v[6], v[7], v[8], v[9]],
    ])
    try:
        center = np.linalg.solve(-quadric[:3, :3], v[6:9])
    except np.linalg.LinAlgError as exc:
        raise ValueError("the fitted quadric has no centre (not an ellipsoid)") from exc
    translate = np.eye(4)
    translate[3, :3] = center
    centred = translate @ quadric @ translate.T
    if centred[3, 3] == 0:
        raise ValueError("the fitted quadric is degenerate (not an ellipsoid)")
    eigenvalues, eigenvectors = np.linalg.eigh(centred[:3, :3] / -centred[3, 3])
    if not np.all(eigenvalues > 0):
        kinds = {1: "hyperboloid of one sheet", 2: "hyperboloid of two sheets"}
        negative = int(np.sum(eigenvalues <= 0))
        raise ValueError(
            "the fitted quadric is not an ellipsoid"
            + (f" ({kinds[negative]})" if negative in kinds else "")
        )
    semi_axes = scale / np.sqrt(eigenvalues)
    # Nearly a cylinder or paraboloid (an eigenvalue close to 0): the quadric is an
    # ellipsoid only by rounding, with an axis or a centre far beyond the points.
    reach = float(np.sqrt((q ** 2).sum(axis=1)).max())
    offset = float(np.linalg.norm(center)) * scale
    if semi_axes.max() > MAX_FIT_REACH * reach or offset > reach:
        what = (f"a semi-axis of {semi_axes.max():.3g}" if semi_axes.max() > MAX_FIT_REACH * reach
                else f"a centre {offset:.3g} from the centroid")
        raise ValueError(
            f"the fitted ellipsoid is degenerate (nearly a cylinder or paraboloid): {what}, "
            f"where the points lie within {reach:.3g} of their centroid")
    return _sorted(semi_axes, eigenvectors, center * scale + shift)


def fitted_ellipsoid(nodes: ArrayLike, faces: ArrayLike, *, weighting: str = "area") -> Ellipsoid:
    """Least-squares ellipsoid fitted to the surface vertices.

    The algebraic fit of SHAPE (constraint A + B + C = 3); see the module notes
    for its limits on angular, elongated or flat particles.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates.
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.
    weighting : {"area", "none"}, default "area"
        ``"area"`` weights each vertex by its share of the surface area;
        ``"none"`` uses unweighted vertices, as SHAPE does.

    Returns
    -------
    Ellipsoid
        The fitted ellipsoid, centred on the centre of the fitted quadric.

    Raises
    ------
    ValueError
        For an unknown ``weighting``, fewer than nine vertices, points that do
        not determine a quadric, or a fitted quadric that is not an ellipsoid.
    """
    if weighting == "area":
        weights = vertex_areas(nodes, faces)
    elif weighting == "none":
        weights = None
    else:
        raise ValueError("weighting must be 'area' or 'none'")
    points = np.asarray(nodes, dtype=float)
    used = np.unique(np.asarray(faces, dtype=int))
    return fit_ellipsoid(points[used], None if weights is None else weights[used])


def surface_samples(nodes: ArrayLike, faces: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over the surface, with the area each one represents.

    Each triangle is split into s x s equal sub-triangles, with s chosen so
    that sub-triangles are at most 1/48 of the particle size across (up to
    s = 64), and sampled at their centroids. The samples are then merged in
    cells aligned with the principal directions of the surface, 1/48 of the
    extent of the samples along each direction (so a thin particle has thin
    cells): each cell gives the area-weighted mean of its
    samples, with their total area. A coarse and a fine mesh of the same
    surface thus give nearly the same points, a few thousand for a compact
    particle, whatever the orientation. Triangles of zero area are left out.
    """
    points = np.asarray(nodes, dtype=float)
    indices = np.asarray(faces, dtype=int)
    tri = points[indices]
    areas = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    keep = areas > 0
    tri, areas = tri[keep], areas[keep]
    if len(tri) == 0:
        return np.zeros((0, 3)), np.zeros(0)
    size = float(np.ptp(tri.reshape(-1, 3), axis=0).max())
    longest = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2).max(axis=1)
    split = np.clip(np.ceil(longest * SAMPLES_PER_SIZE / size), 1, MAX_TRIANGLE_SPLIT).astype(int)
    samples, weights = [], []
    for s in np.unique(split):
        up = [((i + 1 / 3) / s, (j + 1 / 3) / s) for i in range(s) for j in range(s - i)]
        down = [((i + 2 / 3) / s, (j + 2 / 3) / s) for i in range(s) for j in range(s - 1 - i)]
        uv = np.array(up + down)
        barycentric = np.column_stack([1 - uv.sum(axis=1), uv])  # s * s centroids
        chosen = split == s
        samples.append(np.einsum("kc,fcd->fkd", barycentric, tri[chosen]).reshape(-1, 3))
        weights.append(np.repeat(areas[chosen] / len(uv), len(uv)))
    samples, weights = np.concatenate(samples), np.concatenate(weights)
    # Merge in cells aligned with the principal directions, from the centroid.
    centroid = (weights[:, None] * samples).sum(axis=0) / weights.sum()
    local = samples - centroid
    _, directions = np.linalg.eigh((weights[:, None] * local).T @ local)
    local = local @ directions
    extent = np.maximum(np.ptp(local, axis=0), 1e-9 * size)  # thin particles: thin cells
    cell = np.rint(local * (SAMPLES_PER_SIZE / extent)).astype(np.int64)  # symmetric in sign
    _, group = np.unique(cell, axis=0, return_inverse=True)
    group = group.ravel()
    total = np.bincount(group, weights)
    merged = np.column_stack([np.bincount(group, weights * samples[:, k]) for k in range(3)])
    return merged / total[:, None], total


def _rotation(vector: np.ndarray) -> np.ndarray:
    """Rotation matrix of a rotation vector (Rodrigues)."""
    angle = float(np.linalg.norm(vector))
    if angle < 1e-12:
        return np.eye(3)
    k = vector / angle
    cross = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * cross @ cross


def _rotation_vector(matrix: np.ndarray) -> np.ndarray:
    """Rotation vector of a proper rotation matrix."""
    angle = float(np.arccos(np.clip((np.trace(matrix) - 1) / 2, -1.0, 1.0)))
    if angle < 1e-12:
        return np.zeros(3)
    if np.pi - angle < 1e-6:  # half turn: the axis from the symmetric part
        k = np.sqrt(np.clip((np.diag(matrix) + 1) / 2, 0.0, None))
        i = int(np.argmax(k))
        k = (matrix[i] + matrix[:, i]) / (4 * k[i])
        k[i] = np.sqrt(max((matrix[i, i] + 1) / 2, 0.0))
        return angle * k / np.linalg.norm(k)
    axis = np.array([matrix[2, 1] - matrix[1, 2], matrix[0, 2] - matrix[2, 0],
                     matrix[1, 0] - matrix[0, 1]]) / (2 * np.sin(angle))
    return angle * axis


def fit_ellipsoid_geometric(points: ArrayLike, weights: ArrayLike | None = None) -> Ellipsoid:
    """Weighted least-squares ellipsoid minimising the radial distance to ``points``.

    The parameters are the centre, a rotation and the logarithms of the
    semi-axes, so the result is always an ellipsoid. Needs SciPy. Raises
    ``ValueError`` for fewer than nine points, coplanar points, or when the
    fit does not converge to a bounded ellipsoid.
    """
    try:
        from scipy.optimize import least_squares
    except ModuleNotFoundError as exc:
        raise ImportError("the geometric ellipsoid fit requires scipy; install with: "
                          "pip install 'pyshape-particles[analysis]'") from exc
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError("points must be an (N, 3) array")
    w = np.ones(len(p)) if weights is None else np.asarray(weights, dtype=float)
    if w.shape != (len(p),) or np.any(w < 0) or not np.isfinite(w).all():
        raise ValueError("weights must be finite, non-negative and one per point")
    keep = w > 0
    p, w = p[keep], w[keep]
    if len(p) < 9:
        raise ValueError("an ellipsoid fit needs at least nine points with positive weight")
    w = w / w.sum()
    shift = (w[:, None] * p).sum(axis=0)
    q = p - shift
    covariance = (w[:, None] * q).T @ q
    variances, axes = np.linalg.eigh(covariance)
    scale = float(np.sqrt(variances.sum()))
    if not scale > 0:
        raise ValueError("points are all at the same location")
    if variances[0] <= 1e-12 * variances[-1]:
        raise ValueError("the points are coplanar (no ellipsoid)")
    if np.linalg.det(axes) < 0:
        axes[:, 0] = -axes[:, 0]
    q = q / scale
    reach = float(np.sqrt((q ** 2).sum(axis=1)).max())
    low = np.log(1e-6 * reach)
    high = np.log(2.0 * reach)
    # Start: the sphere-like ellipsoid with the same second moments of the surface.
    start = np.log(np.sqrt(3.0 * variances) / scale).clip(low + 1e-9, high - 1e-9)
    x0 = np.concatenate([np.zeros(3), _rotation_vector(axes), start])
    root = np.sqrt(w)

    def residuals(x):
        local = (q - x[:3]) @ _rotation(x[3:6])
        semi = np.exp(x[6:])
        radius = np.sqrt(((local / semi) ** 2).sum(axis=1))
        length = np.linalg.norm(local, axis=1)
        return root * length * (1.0 - 1.0 / np.maximum(radius, 1e-12))

    lower = np.concatenate([np.full(3, -reach), np.full(3, -np.inf), np.full(3, low)])
    upper = np.concatenate([np.full(3, reach), np.full(3, np.inf), np.full(3, high)])
    result = least_squares(residuals, x0, bounds=(lower, upper), method="trf", x_scale="jac",
                           gtol=GRADIENT_TOLERANCE)
    if not result.success:
        raise ValueError(f"the ellipsoid fit did not converge ({result.message})")
    if np.any(result.active_mask[6:] != 0):
        raise ValueError("the fitted ellipsoid reached the limit of its semi-axes "
                         "(the surface is not ellipsoid-like)")
    x = result.x
    semi_axes = np.exp(x[6:]) * scale
    return _sorted(semi_axes, _rotation(x[3:6]), x[:3] * scale + shift)


def geometric_ellipsoid(nodes: ArrayLike, faces: ArrayLike) -> Ellipsoid:
    """Ellipsoid fitted to the surface by least squares on the radial distance.

    The surface is sampled by :func:`surface_samples` and fitted by
    :func:`fit_ellipsoid_geometric`; the result is always an ellipsoid, and
    hardly depends on the meshing. Needs SciPy.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates.
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.

    Returns
    -------
    Ellipsoid
        The fitted ellipsoid, centred on its fitted centre.

    Raises
    ------
    ValueError
        For coplanar or too few sample points, or when the fit does not converge
        to a bounded ellipsoid (e.g. a flat open surface).
    ImportError
        If SciPy is not installed (``pyshape-particles[analysis]``).
    """
    samples, weights = surface_samples(nodes, faces)
    return fit_ellipsoid_geometric(samples, weights)
