"""Taubin smoothing of triangle meshes (issue #44).

Meshes of voxel masks are terraced: their surface area is too large and the
Wadell sphericity too low, by an error that does not shrink with resolution
(validation study of issue #43). Taubin's lambda|mu filter (Taubin 1995)
removes this high-frequency terracing while keeping the volume almost
unchanged, unlike plain Laplacian smoothing, which shrinks the particle.

Each pass moves every vertex towards the mean of its neighbours by ``lam``
(shrinking step) and then away from it by ``mu`` (``mu < -lam``, inflating
step). Vertices on open boundaries stay fixed. Only NumPy is needed.
"""
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike

#: Default weights: pass band k_PB = 1/lam + 1/mu ~ 0.11, as recommended by Taubin.
TAUBIN_LAMBDA = 0.5
TAUBIN_MU = -0.53


def taubin_smooth(nodes: ArrayLike, faces: ArrayLike, iterations: int, *,
                  lam: float = TAUBIN_LAMBDA, mu: float = TAUBIN_MU) -> np.ndarray:
    """Vertices after ``iterations`` Taubin passes; the faces are unchanged.

    The neighbours of a vertex are those it shares an edge with (uniform
    weights). Vertices on an edge used by one triangle only (an open
    boundary) are not moved. NumPy only.

    Parameters
    ----------
    nodes : (N, 3) array_like of float
        Vertex coordinates (not modified).
    faces : (M, 3) array_like of int
        Triangles as 0-based vertex indices.
    iterations : int
        Number of passes, 0 or more; 0 returns a copy of ``nodes``.
    lam : float, default 0.5
        Weight of the shrinking step of each pass.
    mu : float, default -0.53
        Weight of the inflating step; ``0 < lam < -mu``.

    Returns
    -------
    (N, 3) ndarray of float
        The smoothed vertices.

    Raises
    ------
    ValueError
        If ``iterations`` is negative or not ``0 < lam < -mu``.
    """
    points = np.array(nodes, dtype=float)
    tri = np.asarray(faces, dtype=np.intp)
    if iterations < 0:
        raise ValueError("the number of smoothing iterations must be 0 or more")
    if not -mu > lam > 0:
        raise ValueError("Taubin smoothing needs 0 < lam < -mu")
    if iterations == 0 or len(tri) == 0:
        return points
    edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    keys = np.sort(edges, axis=1)
    unique, counts = np.unique(keys, axis=0, return_counts=True)
    a, b = unique[:, 0], unique[:, 1]
    degree = np.bincount(np.concatenate([a, b]), minlength=len(points)).astype(float)
    movable = degree > 0
    boundary = unique[counts == 1]
    movable[boundary.ravel()] = False
    weight = np.zeros(len(points))
    weight[movable] = 1.0 / degree[movable]

    def step(p, factor):
        total = np.zeros_like(p)
        np.add.at(total, a, p[b])
        np.add.at(total, b, p[a])
        return p + factor * (total * weight[:, None] - p * (weight > 0)[:, None])

    for _ in range(int(iterations)):
        points = step(step(points, lam), mu)
    return points
