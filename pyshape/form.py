import numpy as np
from typing import Tuple

def convexity(volume: float, volume_convex_hull: float) -> float:
    """Convexity: the volume of the particle over the volume of its convex hull (1 for a convex particle).

    Parameters
    ----------
    volume : float
        Volume of the particle (>= 0).
    volume_convex_hull : float
        Volume of its convex hull (> 0).

    Returns
    -------
    float

    Raises
    ------
    ValueError
        If ``volume`` < 0 or ``volume_convex_hull`` <= 0.
    """
    if volume_convex_hull <= 0:
        raise ValueError("volume_convex_hull must be > 0")
    if volume < 0:
        raise ValueError("volume must be >= 0")
    return float(volume / volume_convex_hull)


def sphericity_wadell(volume: float, surface_area: float) -> float:
    """Wadell sphericity: the surface area of the sphere of equal volume over the particle's surface area (1 for a sphere).

    Parameters
    ----------
    volume : float
        Volume of the particle (>= 0).
    surface_area : float
        Its surface area (> 0), in matching units.

    Returns
    -------
    float

    Raises
    ------
    ValueError
        If ``volume`` < 0 or ``surface_area`` <= 0.
    """
    if volume < 0:
        raise ValueError("volume must be >= 0")
    if surface_area <= 0:
        raise ValueError("surface_area must be > 0")
    # Equivalent to phi = pi^(1/3) * (6V)^(2/3) / A
    return float(6.0 * volume / (((6.0 * volume / np.pi) ** (1.0 / 3.0)) * surface_area))


def sphericity_krumbein(S: float, I: float, L: float) -> float:
    """Krumbein sphericity (I * S / L**2) ** (1/3), from the principal dimensions S <= I <= L.

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    float

    Raises
    ------
    ValueError
        If a dimension is negative or L is not positive.
    """
    if L <= 0 or I < 0 or S < 0:
        raise ValueError("dimensions must be non-negative and L > 0")
    return float(((I * S) / (L * L)) ** (1.0 / 3.0))


def surface_orientation_tensor(nodes: np.ndarray, faces: np.ndarray) -> Tuple[float, float, float, np.ndarray, np.ndarray]:
    """
    Surface orientation tensor and shape indices (Bagi & Orosz, 2020;
    Orosz, Angelidakis & Bagi, 2021, Powder Technol. 394, 312-325).

    Parameters
    ----------
    nodes : (N,3) float array
    faces : (M,3) int array (0-based). 1-based faces are auto-detected and converted.

    Returns
    -------
    C, F, E : floats
        Compactness C = f3/f1, flakiness F = (f1 - f2)/f1 and elongation
        E = (f2 - f3)/f1 (Orosz et al., 2021, Eqs. 3-5); C + F + E = 1.
    eigen_values : (3,) array, descending
    eigen_vectors : (3,3) array, columns correspond to eigen_values order
    """
    nodes = np.asarray(nodes, dtype=float)
    faces = np.asarray(faces, dtype=int)

    if nodes.ndim != 2 or nodes.shape[1] != 3:
        raise ValueError("nodes must have shape (N, 3)")
    if faces.ndim != 2 or faces.shape[1] != 3:
        raise ValueError("faces must have shape (M, 3)")

    # Auto-detect 1-based indexing
    if faces.size and faces.min() == 1 and faces.max() == nodes.shape[0]:
        faces = faces - 1
    if faces.size and (faces.min() < 0 or faces.max() >= nodes.shape[0]):
        raise ValueError("face indices out of range for nodes array")

    # Triangle normals and areas
    A = nodes[faces[:, 0]]
    B = nodes[faces[:, 1]]
    Cn = nodes[faces[:, 2]]
    e_AB = B - A
    e_BC = Cn - B
    v = np.cross(e_AB, e_BC)
    areas = 0.5 * np.linalg.norm(v, axis=1)

    # normals normalised; handle zero-area faces safely
    norms = np.linalg.norm(v, axis=1)
    with np.errstate(invalid='ignore', divide='ignore'):
        n = np.divide(v, norms[:, None], out=np.zeros_like(v), where=norms[:, None] > 0)

    total_area = areas.sum()
    if total_area <= 0:
        raise ValueError("total surface area is zero; mesh may be degenerate")

    # Orientation tensor f = (1/A) sum_k A_k n_k n_k^T
    f = np.einsum("k,ki,kj->ij", areas, n, n) / total_area

    # Eigen decomposition and sort descending
    vals, vecs = np.linalg.eig(f)
    order = np.argsort(vals)[::-1]
    eigen_values = np.real(vals[order])
    eigen_vectors = np.real(vecs[:, order])

    f1, f2, f3 = eigen_values
    # Avoid division by zero: f1 should be > 0 for a valid tensor
    if f1 <= 0:
        raise ValueError("largest eigenvalue non-positive; invalid orientation tensor")

    C = float(f3 / f1)
    F = float((f1 - f2) / f1)
    E = float((f2 - f3) / f1)
    return C, F, E, eigen_values, eigen_vectors


def form_functions_1(surface_area: float, volume: float, volume_convex_hull: float) -> Tuple[float, float]:
    """
    Python port of Form_functions_1.m

    Parameters
    ----------
    surface_area : float
        Surface area of the particle.
    volume : float
        Its volume.
    volume_convex_hull : float
        Volume of its convex hull.

    Returns
    -------
    convexity, sphericity_wadell : float
        As :func:`convexity` and :func:`sphericity_wadell`.
    """
    con = convexity(volume, volume_convex_hull)
    spW = sphericity_wadell(volume, surface_area)
    return con, spW


def form_functions_2(S: float, I: float, L: float) -> Tuple[float, float, float, float, float, float, float]:
    """
    Python port of Form_functions_2.m

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    spK, flP, elP, flK, elK, SIZ, ILZ : float
        Krumbein sphericity, flatness and elongation of Potticary et al. and of
        Kong and Fonseca, and the Zingg ratios S/I and I/L.
    """
    spK = sphericity_krumbein(S, I, L)
    flP, elP = form_parameters_potticary_et_al(S, I, L)
    flK, elK = form_parameters_kong_and_fonseca(S, I, L)
    SIZ, ILZ = form_parameters_zingg(S, I, L)
    return spK, flP, elP, flK, elK, SIZ, ILZ


def form_parameters_kong_and_fonseca(S: float, I: float, L: float) -> Tuple[float, float]:
    """Flatness (I - S) / I and elongation (L - I) / L of Kong and Fonseca (2018), as a tuple.

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    flatness, elongation : float
    """
    flatness = (I - S) / I if I != 0 else 0.0
    elongation = (L - I) / L if L != 0 else 0.0
    return float(flatness), float(elongation)


def form_parameters_potticary_et_al(S: float, I: float, L: float) -> Tuple[float, float]:
    """Flatness 2 (I - S) / (L + I + S) and elongation (L - I) / (L + I + S) of Potticary et al. (2015), as a tuple.

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    flatness, elongation : float
    """
    denom = (L + I + S)
    if denom == 0:
        return 0.0, 0.0
    flatness = 2.0 * (I - S) / denom
    elongation = (L - I) / denom
    return float(flatness), float(elongation)


def form_parameters_angelidakis_et_al(S: float, I: float, L: float) -> Tuple[float, float]:
    """Flatness and elongation of Angelidakis et al. (2022, Powder Technol. 396,
    689-695, Eq. 5; published online in 2021, the year given in SHAPE's
    Form_parameters_Angelidakis_et_al.m), with c, b, a = S, I, L.

    Both lie in [0, 1] and flatness + elongation = (L - S) / (L + S), so the
    feasible chart domain is the triangle below flatness + elongation = 1.
    A sphere (S = I = L) maps to the origin.

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    flatness, elongation : float

    Raises
    ------
    ValueError
        If a dimension is negative or L is not positive.
    """
    if L <= 0 or I < 0 or S < 0:
        raise ValueError("dimensions must be non-negative and L > 0")
    a, b, c = L, I, S
    flatness = b * b / (a * c + b * b) - c / (a + c)
    elongation = a * c / (a * c + b * b) - c / (a + c)
    return float(flatness), float(elongation)


#: The four form classes of the Zingg diagram, in Zingg's (1935) order.
FORM_CLASSES = ("flat", "compact", "bladed", "elongated")
#: Ways to divide the Zingg diagram (S/I across, I/L up) into the four classes.
FORM_CLASSIFICATIONS = {
    "angelidakis": "Angelidakis et al. (2022): flatness and elongation (Eq. 5) above 0.2",
    "zingg": "Zingg (1935): S/I and I/L below 2/3",
}
ANGELIDAKIS_LIMIT = 0.2   # at S/I = I/L = 2/3 both indices are 0.19 (0.2 in the paper's text)
ZINGG_LIMIT = 2.0 / 3.0


def check_classification(classification: str) -> None:
    """Raise ``ValueError`` unless ``classification`` is a key of ``FORM_CLASSIFICATIONS``."""
    if classification not in FORM_CLASSIFICATIONS:
        raise ValueError(f"Unknown classification '{classification}'. "
                         f"Choose one of: {', '.join(FORM_CLASSIFICATIONS)}")


def form_class(S: float, I: float, L: float, classification: str = "angelidakis") -> str:
    """Form class of a particle: ``"flat"``, ``"compact"``, ``"bladed"`` or ``"elongated"``.

    Both classifications use the Zingg diagram. ``"zingg"`` (Zingg, 1935)
    divides it at S/I = 2/3 and I/L = 2/3. ``"angelidakis"`` (Angelidakis et
    al., 2022, Fig. 6a; the default) divides it where their flatness or
    elongation (:func:`form_parameters_angelidakis_et_al`) is 0.2.

    The compact regions nearly coincide, and the Angelidakis one is the
    larger: at S/I = I/L = 2/3 both indices are 0.192 (the paper's text
    rounds this to 0.2), below the limit, so Zingg's compact square lies
    wholly inside the Angelidakis compact region. The Angelidakis boundaries
    meet on the diagonal at S/I = I/L = sqrt(3/7) = 0.655 and reach 2/3 only
    at I/L = 1 or S/I = 1, so they add a thin strip along the two inner edges
    of Zingg's square, widest at its corner. Elsewhere the schemes differ
    more: very flat or very elongated particles that the Zingg boundaries
    call bladed become flat or elongated.

    A particle above the flatness limit only is flat, above the elongation
    limit only elongated, above both bladed, and compact otherwise (a value
    on a boundary counts as compact).
    """
    check_classification(classification)
    if not (L > 0 and I > 0 and S >= 0):
        raise ValueError("dimensions must be positive")
    if classification == "zingg":
        flat, elongated = S / I < ZINGG_LIMIT, I / L < ZINGG_LIMIT
    else:
        flatness, elongation = form_parameters_angelidakis_et_al(S, I, L)
        flat, elongated = flatness > ANGELIDAKIS_LIMIT, elongation > ANGELIDAKIS_LIMIT
    if flat and elongated:
        return "bladed"
    return "flat" if flat else "elongated" if elongated else "compact"


def form_parameters_zingg(S: float, I: float, L: float) -> Tuple[float, float]:
    """Zingg ratios (S / I, I / L), i.e. (c/b, b/a), as a tuple; the axes of the Zingg diagram.

    Parameters
    ----------
    S, I, L : float
        Principal dimensions, S <= I <= L.

    Returns
    -------
    s_over_i, i_over_l : float
    """
    c_over_b = S / I if I != 0 else 0.0
    b_over_a = I / L if L != 0 else 0.0
    return float(c_over_b), float(b_over_a)
