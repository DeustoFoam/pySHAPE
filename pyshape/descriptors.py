"""Help texts for the results and controls of the pySHAPE interfaces.

Every result of :func:`pyshape.compute_metrics` has an entry in ``METRICS``,
keyed by its stable metric key (never by its label or group, which may
change). Each entry has:

``short``
    One line, shown as a tooltip.
``description``
    A few sentences: what the result measures and how to read it.
``formula``
    The definition in plain text ("" when there is none).
``depends_on``
    What the result needs: a closed mesh, the principal dimensions S, I, L
    (and so the bounding-box method), SciPy, ...
``references``
    Keys of ``REFERENCES``.

``CONTROLS`` holds the same fields (``formula`` and ``depends_on`` may be
empty) for the controls of the browser interface, keyed by a control name. ``AXES_METHODS`` explains each choice of the principal-axes
control, keyed by the method name of :data:`pyshape.bounding.AXES_METHODS`;
``GROUPS`` gives an optional line for result groups. The browser interface
reads all of this from ``GET /api/descriptors`` (:func:`as_dict`).

The module has no NumPy or UI imports, so it can be used anywhere.
"""
from __future__ import annotations

from typing import Iterable, Optional

REFERENCES: dict[str, dict[str, str]] = {
    "shape2021": {
        "citation": "Angelidakis, V., Nadimi, S. and Utili, S., 2021. SHape Analyser for "
                    "Particle Engineering (SHAPE): Seamless characterisation and simplification "
                    "of particle morphology from imaging data. Computer Physics Communications, "
                    "265, 107983.",
        "url": "https://doi.org/10.1016/j.cpc.2021.107983",
    },
    "wadell1932": {"citation": "Wadell (1932).", "url": ""},
    "krumbein1941": {"citation": "Krumbein (1941).", "url": ""},
    "zingg1935": {"citation": "Zingg (1935).", "url": ""},
    "potticary2015": {"citation": "Potticary et al. (2015).", "url": ""},
    "kongfonseca2018": {"citation": "Kong and Fonseca (2018).", "url": ""},
    "angelidakis2022": {
        "citation": "Angelidakis et al. (2022). Powder Technology, 396, 689-695.",
        "url": "",
    },
    "bagiorosz2020": {
        "citation": "Bagi and Orosz (2020). ECMS 2020, 256-260.",
        "url": "https://doi.org/10.7148/2020-0256",
    },
    "orosz2021": {
        "citation": "Orosz, Angelidakis and Bagi (2021). Powder Technology, 394, 312-325.",
        "url": "https://doi.org/10.1016/j.powtec.2021.08.054",
    },
    "tonon2005": {"citation": "Tonon (2005).", "url": ""},
    "taubin1995": {
        "citation": "Taubin (1995). A signal processing approach to fair surface design. "
                    "Proceedings of SIGGRAPH 95, 351-358.",
        "url": "",
    },
    "welzl1991": {
        "citation": "Welzl (1991). Smallest enclosing disks (balls and ellipsoids). Lecture "
                    "Notes in Computer Science, 555, 359-370.",
        "url": "https://doi.org/10.1007/BFb0038202",
    },
    "garland1997": {
        "citation": "Garland, M. and Heckbert, P.S., 1997. Surface simplification using "
                    "quadric error metrics. Proceedings of SIGGRAPH 97, 209-216.",
        "url": "https://doi.org/10.1145/258734.258849",
    },
}

_BOX = ("The principal dimensions S, I, L, and so the method chosen under Principal "
        "dimensions (S, I, L): a bounding box or an equivalent ellipsoid (of the outer "
        "surface when cavities are kept).")
_NO_BOX = "Not on any bounding box."
_ORIENTATION_NOTE = (
    " These indices come from the surface normals only; they are not the box-based "
    "flatness and elongation of Potticary et al., Kong & Fonseca or Angelidakis et al."
)
_MATERIAL_NOTE = (" With cavities kept (cavities = keep), it refers to the material: the cavities "
                  "are excluded.")
_ENVELOPE_NOTE = (" With cavities kept (cavities = keep), only the outer surface is used, so "
                  "internal cavities do not change it.")


def _entry(short: str, description: str, formula: str = "", depends_on: str = "",
           references: tuple[str, ...] = ()) -> dict[str, object]:
    return {"short": short, "description": description, "formula": formula,
            "depends_on": depends_on, "references": list(references)}


METRICS: dict[str, dict[str, object]] = {
    "n_vertices": _entry(
        "Number of vertices of the analysed mesh.",
        "Vertices of the triangle mesh after preparation (orientation of closed shells and, "
        "for several shells, their solid union; with cavities kept, the cavity walls are "
        "included). It describes the mesh, not the particle.",
        depends_on="The mesh resolution only."),
    "n_faces": _entry(
        "Number of triangles of the analysed mesh.",
        "Triangles of the mesh after preparation (orientation of closed shells and, for "
        "several shells, their solid union; with cavities kept, the cavity walls are "
        "included). It describes the mesh, not the particle.",
        depends_on="The mesh resolution only."),
    "surface_area": _entry(
        "Total area of the triangles of the surface.",
        "Sum of the areas of all triangles of the analysed surface. For several overlapping "
        "shells, internal surfaces of the solid union are excluded. With cavities kept "
        "(cavities = keep), the cavity walls are included (the surface of the material); "
        "the outer surface alone is surface_area_outer. Available for open meshes too.",
        "A = Σ ½ |(b − a) × (c − a)| over the triangles (a, b, c)",
        _NO_BOX, ("shape2021",)),
    "surface_area_outer": _entry(
        "Area of the outer surface (envelope), without cavity walls.",
        "Area of the envelope: the outer surface with cavities filled. It equals the surface "
        "area unless cavities are kept (cavities = keep) and the particle has cavities. "
        "Wadell sphericity uses it.",
        "A_outer = Σ ½ |(b − a) × (c − a)| over the triangles of the envelope",
        _NO_BOX),
    "n_cavities": _entry(
        "Number of internal cavities (cavities = keep).",
        "Closed shells that lie inside an odd number of other shells (even-odd rule): a shell "
        "inside the outer surface is a cavity, a shell inside a cavity a solid island. "
        "Overlapping cavity shells merge and count as one cavity. 0 for a single shell or an "
        "open mesh. Unavailable with cavities = fill, where every shell is treated as solid "
        "(as for the spheres of a clump).",
        depends_on="Closed shells; cavities = keep. " + _NO_BOX),
    "cavity_volume": _entry(
        "Volume of the cavities (envelope volume minus material volume).",
        "Volume enclosed by the outer surface but not occupied by material: the cavities, "
        "minus any solid islands inside them. Unavailable with cavities = fill.",
        "V_cavity = V_envelope − V",
        "A closed mesh; cavities = keep. " + _NO_BOX),
    "porosity": _entry(
        "Cavity volume divided by the envelope volume.",
        "Fraction of the particle's envelope occupied by internal cavities (closed porosity "
        "only; open pores and surface roughness are part of the outer surface). Unavailable "
        "with cavities = fill.",
        "φ = V_cavity / V_envelope",
        "A closed mesh; cavities = keep. " + _NO_BOX),
    "volume": _entry(
        "Volume enclosed by the closed surface.",
        "Volume of the solid bounded by the surface, as the sum of signed tetrahedra joining "
        "each triangle to a reference point. It needs a closed, consistently oriented mesh; "
        "for open meshes it is unavailable. Overlapping shells count once." + _MATERIAL_NOTE,
        "V = Σ (1/6) (a − o) · ((b − o) × (c − o)), o = reference point",
        "A closed mesh. " + _NO_BOX, ("shape2021",)),
    **{
        f"centroid_{axis}": _entry(
            f"{axis.upper()} coordinate of the volume centroid.",
            f"{axis.upper()} coordinate of the centre of volume of the solid, in the "
            "coordinate system of the file (converted to the output units). It needs a "
            "closed mesh." + _MATERIAL_NOTE,
            "centroid = Σ V_t (a + b + c + o)/4 / V over the signed tetrahedra t",
            "A closed mesh and the position of the particle in the file.",
            ("shape2021",))
        for axis in "xyz"
    },
    **{
        f"inertia_I{i}": _entry(
            f"Principal moment of inertia I{i} per unit density ({order}).",
            "Eigenvalues of the inertia tensor of the solid about its centroid, for a "
            "density of 1 (multiply by the density for the mass moments), sorted I1 ≤ I2 ≤ I3. "
            "Computed exactly from signed tetrahedra on the closed surface. Units: "
            "length to the fifth power." + _MATERIAL_NOTE,
            "I = ∫ (|r|² 1 − r rᵀ) dV about the centroid; I1 ≤ I2 ≤ I3 are its eigenvalues",
            "A closed mesh. " + _NO_BOX, ("tonon2005", "shape2021"))
        for i, order in ((1, "smallest"), (2, "intermediate"), (3, "largest"))
    },
    "bounding_sphere_diameter": _entry(
        "Diameter of the smallest sphere that contains the particle.",
        "Diameter of the minimal bounding (circumscribed) sphere of the vertices, as SHAPE's "
        "Minimal_bounding_sphere, computed exactly with Welzl's algorithm. It does not depend "
        "on the orientation or position of the particle, and it is at least the long "
        "dimension of any box (for a sphere it equals its diameter). Available for open "
        "meshes too.",
        "D = 2 min over centres c of max |x − c| over the vertices x",
        "The vertices only (in practice those of the convex hull). " + _NO_BOX,
        ("welzl1991", "shape2021")),
    "sphericity_wadell": _entry(
        "Surface area of the sphere of equal volume divided by the particle's surface area.",
        "True sphericity: 1 for a sphere and smaller for any other shape. It uses only the "
        "volume and surface area, so it needs a closed mesh but no bounding box. It is "
        "sensitive to surface roughness and to mesh noise, which increase the area. With "
        "cavities kept (cavities = keep), V and A are those of the outer surface (envelope "
        "volume and surface_area_outer), so internal cavities do not change it.",
        "Ψ = π^(1/3) (6V)^(2/3) / A",
        "A closed mesh. " + _NO_BOX, ("wadell1932", "shape2021")),
    "convexity": _entry(
        "Volume of the particle divided by the volume of its convex hull.",
        "1 for a convex particle, smaller when the particle has concavities. The convex hull "
        "is the smallest convex solid that contains every vertex. With cavities kept "
        "(cavities = keep), V is the volume enclosed by the outer surface (cavities filled), "
        "so internal cavities do not change it.",
        "Convexity = V / V_convex_hull",
        "A closed mesh and SciPy (pyshape-particles[analysis]). " + _NO_BOX, ("shape2021",)),
    "orientation_C": _entry(
        "Compactness C from the surface orientation tensor (1 for a sphere).",
        "The surface orientation tensor F = (1/A) Σ A_t n_t n_tᵀ averages the directions of "
        "the unit face normals n_t, weighted by triangle area A_t. With its eigenvalues "
        "f1 ≥ f2 ≥ f3, compactness C is near 1 when normals point evenly in all directions "
        "(sphere, cube and any shape with cubic or icosahedral symmetry) and small for flat "
        "or elongated particles. C + F + E = 1." + _ORIENTATION_NOTE + _ENVELOPE_NOTE,
        "C = f3 / f1",
        _NO_BOX + " Only face normals and areas; refining the mesh does not bias it.",
        ("bagiorosz2020", "orosz2021")),
    "orientation_F": _entry(
        "Flakiness F from the surface orientation tensor (large for flat particles).",
        "With the eigenvalues f1 ≥ f2 ≥ f3 of the surface orientation tensor "
        "F = (1/A) Σ A_t n_t n_tᵀ, flakiness is large when most of the surface faces one "
        "direction, as for a flat particle. It is 0 for a sphere. C + F + E = 1."
        + _ORIENTATION_NOTE + _ENVELOPE_NOTE,
        "F = (f1 − f2) / f1",
        _NO_BOX + " Only face normals and areas.", ("bagiorosz2020", "orosz2021")),
    "orientation_E": _entry(
        "Elongation E from the surface orientation tensor (large for rod-like particles).",
        "With the eigenvalues f1 ≥ f2 ≥ f3 of the surface orientation tensor "
        "F = (1/A) Σ A_t n_t n_tᵀ, elongation is large when the normals lie mostly in one "
        "plane, as for a rod. It is 0 for a sphere. C + F + E = 1." + _ORIENTATION_NOTE
        + _ENVELOPE_NOTE,
        "E = (f2 − f3) / f1",
        _NO_BOX + " Only face normals and areas.", ("bagiorosz2020", "orosz2021")),
    **{
        f"orientation_eig{i}": _entry(
            f"Eigenvalue f{i} of the surface orientation tensor ({order}).",
            "Eigenvalues f1 ≥ f2 ≥ f3 of the surface orientation tensor "
            "F = (1/A) Σ A_t n_t n_tᵀ (n_t unit normal, A_t area of triangle t). They sum "
            "to 1; for a sphere each is 1/3. Compactness, flakiness and elongation are "
            "built from them." + _ENVELOPE_NOTE,
            "f1 ≥ f2 ≥ f3, f1 + f2 + f3 = 1",
            _NO_BOX + " Only face normals and areas.", ("bagiorosz2020", "orosz2021"))
        for i, order in ((1, "largest"), (2, "intermediate"), (3, "smallest"))
    },
    **{
        f"axis_{axis}": _entry(
            f"{name} principal dimension {axis} (S ≤ I ≤ L).",
            f"{name} principal dimension, measured with the method chosen under Principal "
            "dimensions (S, I, L): an edge of the PCA, minimal (volume, surface area or edge "
            "sum) or axis-aligned box, or a full axis of the inertia-equivalent or fitted "
            "ellipsoid, sorted so that S ≤ I ≤ L. "
            "Every index computed from S, I, L "
            "(Krumbein sphericity, Zingg ratios, flatness and elongation) inherits the "
            "method. With cavities kept (cavities = keep), S, I, L are measured on the outer "
            "surface (for the inertia-equivalent ellipsoid, from its volume and inertia), so "
            "internal cavities do not change them.",
            "S ≤ I ≤ L: box edges, or full ellipsoid axes 2c ≤ 2b ≤ 2a",
            _BOX, ("shape2021",))
        for axis, name in (("S", "Short"), ("I", "Intermediate"), ("L", "Long"))
    },
    "sphericity_krumbein": _entry(
        "Sphericity from the principal dimensions: (I·S / L²)^(1/3).",
        "Krumbein's intercept sphericity: 1 when S = I = L and smaller for flat or elongated "
        "particles. It uses only the principal dimensions, not the surface.",
        "ψ_K = (I S / L²)^(1/3)",
        _BOX, ("krumbein1941", "shape2021")),
    "potticary_flatness": _entry(
        "Flatness of Potticary et al.: 2(I − S) / (L + I + S).",
        "Flatness index from the principal dimensions; 0 when S = I.",
        "Flatness = 2 (I − S) / (L + I + S)",
        _BOX, ("potticary2015", "shape2021")),
    "potticary_elongation": _entry(
        "Elongation of Potticary et al.: (L − I) / (L + I + S).",
        "Elongation index from the principal dimensions; 0 when I = L.",
        "Elongation = (L − I) / (L + I + S)",
        _BOX, ("potticary2015", "shape2021")),
    "kongfonseca_flatness": _entry(
        "Flatness of Kong & Fonseca: (I − S) / I.",
        "Flatness index from the principal dimensions, between 0 (S = I) and 1.",
        "Flatness = (I − S) / I",
        _BOX, ("kongfonseca2018", "shape2021")),
    "kongfonseca_elongation": _entry(
        "Elongation of Kong & Fonseca: (L − I) / L.",
        "Elongation index from the principal dimensions, between 0 (I = L) and 1.",
        "Elongation = (L − I) / L",
        _BOX, ("kongfonseca2018", "shape2021")),
    "angelidakis_flatness": _entry(
        "Flatness of Angelidakis et al.: I² / (L·S + I²) − S / (L + S).",
        "Flatness index from the principal dimensions, in [0, 1]. With elongation it maps a "
        "particle to a point of a triangular chart (flatness + elongation = (L − S)/(L + S) "
        "≤ 1); a sphere is at the origin.",
        "Flatness = I² / (L S + I²) − S / (L + S)",
        _BOX, ("angelidakis2022",)),
    "angelidakis_elongation": _entry(
        "Elongation of Angelidakis et al.: L·S / (L·S + I²) − S / (L + S).",
        "Elongation index from the principal dimensions, in [0, 1]. With flatness it maps a "
        "particle to a point of a triangular chart (flatness + elongation = (L − S)/(L + S) "
        "≤ 1); a sphere is at the origin.",
        "Elongation = L S / (L S + I²) − S / (L + S)",
        _BOX, ("angelidakis2022",)),
    "zingg_SI": _entry(
        "Zingg ratio S/I (small for flat particles).",
        "Ratio of the short to the intermediate dimension. With I/L it places the particle on "
        "the Zingg diagram, in one of the form classes Flat, Compact, Bladed and Elongated: "
        "those of Angelidakis et al. (2022) by default, or those of Zingg (1935), divided at "
        "2/3.",
        "S / I",
        _BOX, ("zingg1935", "angelidakis2022", "shape2021")),
    "zingg_IL": _entry(
        "Zingg ratio I/L (small for elongated particles).",
        "Ratio of the intermediate to the long dimension. With S/I it places the particle on "
        "the Zingg diagram, in one of the form classes Flat, Compact, Bladed and Elongated: "
        "those of Angelidakis et al. (2022) by default, or those of Zingg (1935), divided at "
        "2/3.",
        "I / L",
        _BOX, ("zingg1935", "angelidakis2022", "shape2021")),
}

AXES_METHODS: dict[str, dict[str, object]] = {
    "pca": _entry(
        "Box aligned with the principal directions of the vertices (fast).",
        "S, I, L are the extents of the vertices along the principal directions of their "
        "covariance (SHAPE's PCA_points option); the box is centred on the particle, so "
        "the result does not depend on where the particle is. These directions are not "
        "unique for shapes "
        "with isotropic vertex covariance (cubes, regular tetrahedra, octahedra, "
        "icosahedra, spheres), so the box then depends on how the mesh is oriented.",
        depends_on="NumPy only.", references=("shape2021",)),
    "min_volume": _entry(
        "Minimum-volume oriented bounding box (orientation-independent, slower).",
        "S, I, L are the edges of the smallest-volume box that contains the particle "
        "(SHAPE's default minVolume option). Candidate orientations come from the convex "
        "hull (facet normals, edge directions) and are refined locally. The cost grows "
        "roughly quadratically with the number of hull vertices.",
        depends_on="SciPy (pyshape-particles[analysis]).", references=("shape2021",)),
    "min_surface_area": _entry(
        "Oriented bounding box of minimum surface area (orientation-independent, slower).",
        "S, I, L are the edges of the box of smallest surface area 2(SI + SL + IL) that "
        "contains the particle (SHAPE's minSurfaceArea option). The search is the one of "
        "the minimum-volume box, also started from the minimum-volume box, so it takes "
        "about twice as long. The box is usually close to the minimum-volume box.",
        formula="minimise 2 (S I + S L + I L)",
        depends_on="SciPy (pyshape-particles[analysis]).", references=("shape2021",)),
    "min_sum_edges": _entry(
        "Oriented bounding box of minimum S + I + L (orientation-independent, slower).",
        "S, I, L are the edges of the box with the smallest sum S + I + L that contains the "
        "particle (SHAPE's minSumEdges option). The search is the one of the minimum-volume "
        "box, also started from the minimum-volume box, so it takes about twice as long. "
        "Compared with the minimum-volume box, it tends to balance the three edges.",
        formula="minimise S + I + L",
        depends_on="SciPy (pyshape-particles[analysis]).", references=("shape2021",)),
    "aabb": _entry(
        "Box aligned with the X, Y, Z axes of the file (depends on orientation).",
        "S, I, L are the extents of the vertices along the coordinate axes, sorted (SHAPE's "
        "axis-aligned bounding box, AABB). Unlike every other method, the result changes "
        "when the particle is rotated, so it describes the particle only if the particle "
        "is aligned with the axes, e.g. when scanned in a fixed holder; use it for such "
        "particles or for comparison.",
        formula="S ≤ I ≤ L = sorted (x_max − x_min, y_max − y_min, z_max − z_min)",
        depends_on="NumPy only; the orientation of the particle in the file.",
        references=("shape2021",)),
    "inertia_ellipsoid": _entry(
        "Full axes of the ellipsoid with the particle's volume and principal moments of inertia.",
        "S, I, L are the full axes 2c, 2b, 2a of the uniform ellipsoid that has the particle's "
        "volume V and principal moments of inertia, centred on the particle's barycentre "
        "and along its principal directions of "
        "inertia. No fitting is involved: the result is unique, independent of the mesh "
        "position, orientation and of how vertices are distributed, and gives equal lengths for the "
        "Platonic solids. For a cuboid the ratios equal the box ratios. The axes are not "
        "enclosing dimensions: they differ from box dimensions by a factor that depends on "
        "the shape (for a cuboid, √(5/3) ≈ 1.29 times the sides), "
        "so Zingg classes and form indices from them are not directly comparable with "
        "box-based ones. The ellipsoid generally does not have the particle's volume.",
        formula="a² = 5(I2 + I3 − I1)/(2V), b² = 5(I1 + I3 − I2)/(2V), "
                "c² = 5(I1 + I2 − I3)/(2V), with I1 ≤ I2 ≤ I3; S = 2c, I = 2b, L = 2a",
        depends_on="A closed mesh (volume and inertia; those of the outer surface when "
                   "cavities are kept)."),
    "fitted_ellipsoid": _entry(
        "Full axes of the ellipsoid fitted to the surface vertices by least squares.",
        "S, I, L are the full axes 2c, 2b, 2a of the ellipsoid fitted to the surface vertices "
        "by algebraic least squares with the constraint A + B + C = 3, as the fitted "
        "ellipsoid of SHAPE. Its centre is fitted too (it need not be the barycentre), so "
        "the result does not depend on where the particle is. Unlike SHAPE, each vertex is "
        "weighted by its share of the "
        "surface area, and the fitted quadric is checked: if it is not an ellipsoid, or a "
        "degenerate one (a semi-axis over 10 times the particle's reach, e.g. nearly a "
        "cylinder for a coarse cylinder), or the mesh has fewer than nine vertices, S, I, L "
        "and the indices derived from them are reported as unavailable. On angular, elongated or flat particles this algebraic fit "
        "can exaggerate the flatness and elongation, change with the meshing, or give a "
        "hyperboloid; the geometric fit avoids this. The axes are not enclosing dimensions, "
        "so Zingg classes and form indices from them are not directly comparable with "
        "box-based ones.",
        formula="A x² + B y² + C z² + 2D xy + 2E xz + 2F yz + 2G x + 2H y + 2I z + J = 0, "
                "A + B + C = 3; S = 2c, I = 2b, L = 2a",
        depends_on="The surface vertices (at least nine; those of the outer surface when "
                   "cavities are kept).", references=("shape2021",)),
    "geometric_ellipsoid": _entry(
        "Full axes of the ellipsoid fitted to the surface by least squares on the distance.",
        "S, I, L are the full axes 2c, 2b, 2a of the ellipsoid (centre, orientation and three "
        "positive semi-axes) that minimises the area-weighted mean square distance from the "
        "surface, measured along the line through the centre of the ellipsoid. The result is "
        "always an ellipsoid. The surface is sampled with points spread evenly over every "
        "triangle and merged in cells of 1/48 of the particle's extent along each principal "
        "direction, so a cuboid of 8 vertices and a finely meshed one give the same "
        "ellipsoid, and the result does not depend on the position or orientation of the "
        "particle (to about 1e-5, from the sampling). For a 4 × 2 × 1 box, S/I = 0.51 and "
        "I/L = 0.52. Slower than the algebraic fit (typically 20–200 ms per particle). If a "
        "semi-axis reaches 1e-6 or 2 times the largest distance from the surface centroid "
        "(e.g. a flat open surface), S, I, L are reported as unavailable. The axes are not "
        "enclosing dimensions, so Zingg classes and form indices from them are not directly "
        "comparable with box-based ones.",
        formula="min over centre, rotation, a, b, c of Σ w_k d_k², d_k = |p_k − x0| (1 − 1/ρ_k), "
                "ρ_k = ‖diag(1/a, 1/b, 1/c) Rᵀ (p_k − x0)‖; S = 2c, I = 2b, L = 2a",
        depends_on="The surface (that of the outer surface when cavities are kept); SciPy "
                   "(pyshape-particles[analysis])."),
}

CONTROLS: dict[str, dict[str, object]] = {
    "file": _entry(
        "Mesh file of the particle.",
        "STL (ASCII or binary) is read by pySHAPE's built-in parser. OBJ, PLY, OFF, GLB, 3MF "
        "and DAE are read by trimesh (pyshape-particles[mesh]). A tetrahedral mesh (Gmsh .msh, Abaqus "
        ".inp, medit .mesh) becomes the boundary of its tetrahedra; a point cloud (.xyz, .pts) "
        "becomes the convex hull of its points, so concavities are lost. Every mesh becomes a "
        "triangle mesh; "
        "closed shells are oriented and several shells are combined as a solid union, or, "
        "with Nested shells = keep, nested shells become cavities. The mesh is never "
        "repaired: if the surface is open, a warning says whether the openings look like "
        "small gaps left by export or rounding, which the separate command pyshape-repair "
        "can close in a copy of the file, or like holes."),
    "input_units": _entry(
        "Units of the coordinates in the file.",
        "Declares what one unit of the file's coordinates means (µm, mm, cm, m or inch) so "
        "that results can be converted. As-is keeps the coordinates unchanged: results are "
        "then in the file's own units and the output units are ignored."),
    "output_units": _entry(
        "Length unit of the results.",
        "Lengths are given in this unit; areas in its square, volumes in its cube and inertia "
        "per unit density in its fifth power (e.g. mm, mm², mm³, mm⁵). Same as input follows "
        "the input units. Disabled when the input units are as-is. Dimensionless results are "
        "unaffected."),
    "axes": _entry(
        "How the principal dimensions S, I, L are measured.",
        "Chooses how S ≤ I ≤ L are measured: as the edges of a bounding box (PCA, minimum "
        "volume, minimum surface area, minimum edge sum, or aligned with the axes of the "
        "file) or as the full axes of an equivalent ellipsoid "
        "(inertia-equivalent or fitted). It affects only the principal dimensions and the "
        "indices computed from them (Krumbein sphericity, Zingg ratios, flatness and "
        "elongation); the other results do not depend on it. With cavities kept, every "
        "method uses the outer surface.",
        references=("shape2021",)),
    "cavities": _entry(
        "How nested closed shells are treated: all solid (fill) or as cavities (keep).",
        "fill (default): every closed shell is solid and overlapping shells are merged, as for "
        "the spheres of a clump; a shell inside another adds nothing. keep: the even-odd rule "
        "applies, so a shell inside one other shell is a cavity and a shell inside a cavity a "
        "solid island, whatever the winding in the file. With keep, volume, centroid, inertia "
        "and surface area refer to the material, while Wadell sphericity, convexity, the "
        "surface orientation tensor and the principal dimensions refer to the outer surface; "
        "the number of cavities, their volume and the porosity are reported (they are "
        "unavailable with fill). A shell that crosses a shell of the other kind (a cavity "
        "breaking through the outer surface) is an error. In the preview, cavity walls are "
        "orange."),
    "convex_hull": _entry(
        "Analyse the convex hull of the particle instead of the particle.",
        "Every result then refers to the convex hull: the smallest convex solid that contains "
        "every vertex, as SHAPE's Convex_hull particle. Its convexity is 1, and comparing it "
        "with the particle shows how much the concavities change each result. The hull is "
        "always closed, also for an open mesh, and has no cavities. The preview shows the "
        "hull. Needs SciPy (pyshape-particles[analysis]).",
        references=("shape2021",)),
    "meshing": _entry(
        "How each grain is turned into a surface mesh.",
        "Mask (default): marching cubes of the grain's voxels at level 0.5. The surface is "
        "terraced, so at any resolution the surface area is about 8 % too large, the Wadell "
        "sphericity about 0.07 too low, and C, F, E of the orientation tensor off by up to "
        "0.2 (validation study of issue #43). Blurred mask: the voxels are blurred by a "
        "Gaussian of 0.7 voxels first, which removes most of the terracing but shrinks small "
        "grains (by about 2 % of the volume at 20 voxels across, 9 % at 10). Grey values: the "
        "scan itself is meshed at each grain's surface level, within one voxel of the grain, "
        "so that the surface follows the grey values with sub-voxel accuracy where the grain "
        "faces a pore (in the study, area within about 1 % and volume, S, I, L within "
        "tolerance from 20 voxels across); at contacts with other grains it follows the "
        "labels. It needs a scan segmented on this page and takes about as long as the mask. "
        "Grains smaller than 50 (mask), 30 (blurred) or 20 (grey) voxels across get a "
        "warning: below that, the volume may be off by more than 2 % and S, I, L by more "
        "than 5 %. With Taubin smoothing the limit of the mask falls to 40 (10 passes) or 30 "
        "(20 passes), and that of the grey surface rises to 30."),
    "mesh_smoothing": _entry(
        "Taubin smoothing passes applied to each mesh before the analysis (0: none).",
        "Taubin's filter alternates a shrinking and an inflating smoothing step, so it removes "
        "the terracing of meshes built from voxels while keeping the volume almost unchanged. "
        "With 20 passes, the surface area of particles meshed from their voxels was within "
        "about 2 % from 30 voxels across and the volume almost unchanged (validation study of "
        "issue #43); many more passes start to change the volume. It helps any mesh built "
        "from voxels or with visible facets, also on the Single particle and Batch pages. The "
        "smoothed mesh is only analysed: exported STL files keep the mesh as meshed.",
        references=("taubin1995",)),
    "scan_files": _entry(
        "The scan: a folder of TIFF slices, or one TIFF or .npy file.",
        "A greyscale µCT scan (one image per slice, in the natural order of the file names), "
        "or a labelled image in which each grain has its own integer and the background is 0, "
        "as written by segmentation programs (spam, 3D Slicer, Fiji/MorphoLibJ, Avizo). The "
        "files are sent one by one to the pySHAPE server on this computer and deleted when "
        "the page is closed."),
    "voxel_size": _entry(
        "Size of a voxel: XY pixel size and Z spacing between slices.",
        "Lengths, areas, volumes and inertia scale with it. It is never taken from the files: "
        "scanners and reconstruction programs can disagree (the values found in the files are "
        "shown below for information). Leave Z empty when the voxels are cubic."),
    "keep_stl": _entry(
        "Keep the surface mesh of each analysed grain as an STL file.",
        "The mesh of the grain with the meshing chosen in step 6 (voxel mask, blurred mask or "
        "grey values), before any Taubin smoothing, as a binary STL named "
        "after the grain (grain_0001.stl). Coordinates are in the unit of the voxel size, in "
        "the frame of the segmented region, so the grains keep their places when opened together. "
        "The files are written to the working folder, or added to the zip, and can be "
        "analysed again on the Single particle and Batch pages."),
    "export_meshes": _entry(
        "Write the mesh of every segmented grain as an STL file, without analysing it.",
        "The same meshes as the analysis would use, with the meshing chosen in step 6 "
        "(voxel mask, blurred mask or grey values; without the Taubin smoothing, "
        "which is applied only when analysing), named after the grain (grain_0001.stl), in the unit of the voxel size and the frame "
        "of the segmented region. Grains with fewer voxels than the minimum, and with "
        "“Leave out grains cut by the region border” those touching it, are left out. The "
        "files go to the working folder, or are downloaded as a zip; check them in another "
        "program, or analyse them on the Single particle and Batch pages."),
    "work_folder": _entry(
        "Folder where the results are written after the analysis.",
        "By default a pySHAPE folder inside the scan folder, created when needed; Change… "
        "picks another one. It receives the chosen CSV files (the summary, one per grain, or "
        "both), pyshape_settings.txt and, if kept, the STL files, and the meshes exported after the segmentation; files of the same name are replaced. The browser asks once for "
        "permission to write there. Writing to a folder needs Edge or Chrome; other browsers "
        "download the results as a zip."),
    "grey_classes": _entry(
        "Grey-level ranges that define the particles, and those to ignore.",
        "Voxels at or above the lowest bound of the particle classes are solid; connected "
        "solid regions are the grains (split where they touch by the watershed). Each grain "
        "then belongs to the class that contains the median grey value of its interior, so "
        "a mix of densities can be analysed, a small dense inclusion does not change the "
        "grain's class, and grains of an ignore class (e.g. a mineral) are left out. An ignore "
        "range below the particle threshold (e.g. a container wall darker than the grains) "
        "flags the grains that touch it. Each grain's surface is set half-way between the "
        "background and its own grey level."),
    "region": _entry(
        "Part of the volume to segment and analyse (voxel indices, last + 1).",
        "Only this region is read, so large scans can be processed in parts. Memory grows "
        "with the region (roughly 18 bytes per voxel while segmenting). Grains cut by the "
        "region border are truncated."),
    "smoothing": _entry(
        "Gaussian filter applied before the grey-level classes (σ in voxels).",
        "Reduces voxel noise, so that noise does not decide which voxels are solid. 0.5 to 1 "
        "voxel is usually enough; larger values round small features."),
    "min_region": _entry(
        "Noise rule: connected specks and holes smaller than this are removed (voxels).",
        "After the threshold, connected groups of solid voxels smaller than this become "
        "background, and enclosed holes smaller than this become solid, so that noise is "
        "judged by connectivity rather than voxel by voxel."),
    "split": _entry(
        "How touching grains of the same class are separated.",
        "Watershed: the distance map of the solid is split along its saddles, from markers "
        "at its h-maxima. Keep together: each connected region is one grain, which merges "
        "touching grains."),
    "h_maxima": _entry(
        "Depth h of the distance maxima that start a grain (voxels); larger splits less.",
        "A grain is started at each maximum of the distance map that rises at least h voxels "
        "above its surroundings. Too small a value splits elongated or angular grains, too "
        "large a value merges touching ones; check the result on the preview."),
    "memory_limit": _entry(
        "Memory the segmentation may use; a larger region is segmented in blocks.",
        "The segmentation needs about 30 bytes per voxel with the watershed (25 without), "
        "far more than the scan. A region that does not fit is cut into blocks with an "
        "overlapping margin sized from the grains, so that each grain is segmented whole by "
        "one block; the whole scan can then be segmented on any computer, at the cost of "
        "some extra time. Empty: half of the memory free when the segmentation starts. The "
        "labels are kept in a file on disk (5 bytes per voxel), not in memory. Blocks agree "
        "with a single pass for all but a few grains, which a watershed can split slightly "
        "differently where it meets equal distances; the blocks used are recorded in the "
        "settings file. With several processes, the limit is shared between them."),
    "segment_workers": _entry(
        "Processes that segment blocks at the same time (default 1).",
        "A region larger than the memory limit is cut into blocks automatically. With several "
        "processes, blocks are segmented at the same time; each process holds its own block, "
        "so the memory limit is shared between them and the blocks are smaller. Each block is "
        "processed with a margin of overlap around it, sized from the grains, so smaller "
        "blocks spend more of the work in their margins, and the processes also slow each "
        "other down as they share the memory bandwidth. More processes pay off when each "
        "still gets a large block: raise the memory limit with them. On a scan of 1.9 billion "
        "voxels with grains 60 to 100 voxels across, a memory limit of 42 GB took 10.9 "
        "minutes in one process and 5.1 minutes in 4; with the same memory, 8 processes "
        "would cut it into 30 blocks with 126 % extra work in the margins. The plan "
        "(processes, blocks, "
        "extra work in the margins) is shown with the progress, with a warning when the "
        "blocks are mostly margin. The labels are the same as in one process with the same "
        "blocks; the processes are recorded in the settings file."),
    "min_voxels": _entry(
        "Grains with fewer voxels are dropped.",
        "Removes fragments and grains too small to describe; a grain should be at least about "
        "10 voxels across for area-based results."),
    "segment": _entry(
        "Read the region and label its grains.",
        "Applies the classes, the noise rule and the watershed to the region; the grain "
        "outlines are then shown on the preview. A labelled image is read as it is."),
    "exclude_border": _entry(
        "Leave out the grains that touch the border of the region.",
        "Such grains are cut by the border of the region or of the scan, so their shape is "
        "not their own. Without this option they are analysed with a warning."),
    "analyse_grains": _entry(
        "Mesh and analyse every grain.",
        "Each grain is meshed by marching cubes of its voxels, scaled by the voxel size and "
        "analysed like any particle; no files are written on the server. One CSV per grain "
        "and a summary are offered for download."),
    "preview_pick": _entry(
        "Set the selected class to the grey values of an area of the preview.",
        "Click a material on the preview, or drag a rectangle over it: the selected class "
        "(marked in the list of classes) gets the range of grey values of the area, either "
        "from its minimum to its maximum or its average ± 2 standard deviations. A click takes "
        "a small square around the point (side set next to it, in preview pixels). Shift-click "
        "widens the class to include another area. The area is outlined on the preview and "
        "its range is marked on the histogram. Choose 'only reads values' to just inspect."),
    "section_view": _entry(
        "Which section of the scan is shown.",
        "Z shows a slice, Y and X vertical sections. Classes colour each voxel by its grey "
        "value; grains show the result of the segmentation, with their outlines."),
    "strict_stl": _entry(
        "Read STL files only with the built-in parser.",
        "Without it, an STL file that the built-in parser rejects is read by trimesh when it "
        "is installed, with a warning. With it, the parser's error is raised instead."),
    "calculate": _entry(
        "Compute all results for the mesh.",
        "Computes every result with the chosen principal-dimensions method, nested-shell "
        "treatment, surface (particle or convex hull) and output units. "
        "Results that cannot be computed (e.g. volume of an open mesh) are shown as n/a "
        "with the reason."),
    "results": _entry(
        "Results of the particle; tick the ones to export.",
        "Results are grouped by what they depend on (mesh, size and mass, surface-based "
        "form, principal dimensions, form from S, I, L). Hover over a result for a one-line "
        "description and click its "
        "name for the definition, formula and references. Ticked results are exported."),
    "select_all": _entry("Tick every available result for export.",
                         "Ticks all results that have a value."),
    "select_none": _entry("Untick every result.", "Unticks all results."),
    "export": _entry(
        "Save the ticked results as CSV.",
        "Writes one row per ticked result, named by its metric key, with its value and "
        "unit. The first rows name the source file and its reader."),
    "batch_workers": _entry(
        "Processes that analyse files at the same time (default 1).",
        "With more than 1, the page sends that many files at once and the server analyses "
        "them in a pool of worker processes (all cores but one), so several cores are used. "
        "The results are the same as one file at a time; the table still fills in the order "
        "of the files. Each process holds its own mesh, so large meshes need more memory with "
        "more files at once. Python: pyshape-batch --workers N."),
    "suffix": _entry(
        "Text added to the file name of the CSV.",
        "The CSV is named after the mesh file plus this suffix, e.g. particle_SHAPE.csv."),
    "opacity": _entry(
        "Opacity of the surface in the preview (5 to 100 %, default 20 %).",
        "The default is low (20 %), so that what lies behind or inside the surface (the "
        "inner side of the surface, cavity walls, the parts of the X, Y, Z axes inside the "
        "particle) shows through, veiled by the surface; raise it to see the outer surface "
        "alone. Display only.",
    ),
    "surface_sides": _entry(
        "Light blue: outer side of the surface; dark blue: inner side; orange: cavity walls.",
        "Each triangle is coloured by the side that faces the viewer: light blue for the "
        "outer side (its normal points towards the viewer), a darker blue for the inner "
        "side. The inner side shows through openings of open meshes, through a transparent "
        "surface, or where the preview's depth sorting is imperfect; it is not a separate "
        "part of the particle. Closed shells are oriented outwards before display. With "
        "Nested shells = keep, cavity walls are orange: light on the side that faces the "
        "cavity, darker from behind (the side of the material). Display only.",
    ),
    "auto_rotate": _entry(
        "Rotate the preview slowly.",
        "Turns the slow rotation of the 3D preview on or off. Dragging turns the particle "
        "by hand (in the browser, the surface under the pointer follows it; scroll to "
        "zoom). The preview is for display only."),
    "folder": _entry(
        "Folder of mesh files to analyse (or, on the Simplify page, to reduce).",
        "Every mesh file in the folder is processed with the same settings; other files are "
        "ignored."),
    "files": _entry("Individual mesh files to analyse.",
                    "Choose one or more mesh files (on the Batch page, instead of a folder)."),
    "recursive": _entry("Also include mesh files in subfolders.",
                        "Includes mesh files in the subfolders of the chosen folder."),
    "csv_output": _entry(
        "Which CSV files to make: a summary, one per particle, or both.",
        "Summary only (default): pyshape_summary.csv, one row per particle and one column per "
        "result exported by default, with the unit in the header, and the form class (the "
        "classification in its header). One CSV per particle: a parameter,value,unit table "
        "per particle, which also records the units, the method of the principal dimensions, "
        "the treatment of pores, the pySHAPE version, the classification and the form class, "
        "so that a file read alone says how it was made. The two hold the same results. Every run also "
        "writes pyshape_settings.txt, which records the settings of the whole run."),
    "run": _entry("Analyse every chosen file.",
                  "Analyses the files one after the other and makes the chosen CSV files."),
    "stop": _entry("Stop after the file being analysed.",
                   "The files analysed so far stay available for download."),
    "download_all": _entry(
        "Download every result file in one zip file.",
        "The zip holds the CSV files chosen under CSV files (the summary, one CSV per particle "
        "or grain, or both) and pyshape_settings.txt, which records how the results were "
        "computed; on the Batch page each particle's CSV is named after its mesh file, in the "
        "same subfolder, and on the Scan page the kept grain meshes (STL) are included. On "
        "the Simplify page it holds the reduced meshes (STL), simplify_summary.csv (one row "
        "per file), simplify_comparison.csv (every result of both meshes) and "
        "pyshape_settings.txt."),
    "mesh_decimate": _entry(
        "Reduce each mesh with more faces than this before the analysis (0: off).",
        "An advanced option for dense meshes, e.g. from high-resolution scans: each mesh with "
        "more faces than the number given is reduced to about that many faces by quadric "
        "edge collapse, after any smoothing, and corrected to the volume, centroid and "
        "inertia of the full mesh. It pays off for dense smooth meshes, e.g. from laser scans, "
        "whose vertices all lie on the convex hull: the minimum-volume and other optimal "
        "boxes are then much faster. Meshes of voxelised convex grains do not gain: their "
        "terraced hulls have edges in few directions, so the box is found quickly anyway, "
        "and the reduction takes about as long as it saves. The "
        "surface area and the descriptors that use it (sphericities, roughness, orientation "
        "tensor) depend on the face count, so the result carries a warning and "
        "records the reduction; compare only results reduced in the same way. The file is "
        "not changed. The Simplify page offers the other settings, the reduced mesh and a "
        "comparison of the results.", references=("garland1997",)),
    "target_faces": _entry(
        "Number of faces to reduce each mesh to.",
        "Each mesh is reduced by quadric edge collapse: edges are collapsed into the point "
        "closest to the planes of the original faces around them, the cheapest first, many "
        "at a time. A closed mesh stays closed, open edges are kept and no face is turned "
        "over. The reduction stops a few faces below the target, or above it when no edge can "
        "be collapsed without changing the topology or exceeding the largest surface error. "
        "In the validation study (validation/simplify_study.py), the volume stayed within "
        "1 % and S, I, L within 2 % down to 1000 faces without correction and 500 with it; "
        "the surface area of meshes built from voxels falls by several per cent as the "
        "terraces disappear.", references=("garland1997",)),
    "preserve": _entry(
        "Properties of the full mesh that the reduced mesh keeps exactly.",
        "After the reduction the vertices are moved slightly along the surface normals, by a "
        "smooth polynomial of position, so that the reduced mesh has the volume, the centroid "
        "and/or the inertia tensor (principal moments and axes) of the full mesh, to about "
        "1e-12. The inertia-equivalent ellipsoid is then exact too. On an ellipsoid or a "
        "sphere, volume and inertia change together and are matched to about 1e-5. If the "
        "reduction changed the shape too much (the correction would move the surface by more "
        "than 5 % of the particle size or leave more than 1e-4), the mesh is left uncorrected "
        "and the table says why. The surface area is not corrected. Before the reduction "
        "the mesh is prepared as for the analysis (shells oriented, overlapping or nested "
        "shells united), so the reduced mesh has a single surface for each solid part."),
    "max_error": _entry(
        "Largest error allowed for a collapse, in the units of the file.",
        "The error of a collapse is the root mean square distance, weighted by area, from the "
        "new vertex to the planes of the original faces around the collapsed edge. With a "
        "limit, collapses above it are refused, so the reduction may stop above the target "
        "number of faces and fine details stay. Empty: no limit."),
    "simplify_run": _entry(
        "Reduce every chosen file and compare the results.",
        "Sends the files one after the other: each is reduced, the full and the reduced mesh "
        "are analysed with the same settings and the table shows the error of the main "
        "results. Click a row to see both meshes and every result."),
    "download_mesh": _entry(
        "Download the reduced mesh of the selected file as STL.",
        "Binary STL when the coordinates are exact in single precision, otherwise ASCII, in "
        "the units of the uploaded file; named after the file and its new number of faces."),
    "comparison": _entry(
        "Every result of the full and the reduced mesh, with the error.",
        "Error: relative (reduced / full − 1) for results with a unit, except the centroid, "
        "and the difference (reduced − full) for dimensionless results and the centroid. The "
        "vertex and face counts are those of each mesh and have no error: their change is "
        "the reduction itself."),
    "result_histogram": _entry(
        "Distribution of one result over the analysed particles.",
        "Number of particles in each bin of the chosen result. The bins have a round width; "
        "automatic chooses their number from the number of particles and the spread of the "
        "values (the larger of Sturges' and Freedman-Diaconis' rules, 5 to 40 bins). On the "
        "Scan page the bars are split by grain class. The equivalent diameter is that of the "
        "sphere with the particle's volume. The table gives the number of particles, mean, "
        "standard deviation, minimum, D10, D50, D90 and maximum, per class when there are "
        "several (D values as on the cumulative curve). "
        "Hover over a bar, or focus the chart and use the arrow keys, to read its range and "
        "count.",
        "Equivalent diameter d = (6 V / π)^(1/3)"),
    "result_cumulative": _entry(
        "Cumulative curve of the chosen result, by number or by volume.",
        "Share of the particles below each value of the result chosen for the histogram, on "
        "the same particles. By number, each particle counts once; by volume, each counts "
        "with its volume, which for one density is its mass, as in a sieve analysis (with "
        "the equivalent diameter it is a particle size distribution). Each particle sits at "
        "the middle of its own share, and the curve joins these points, so D50 by number is "
        "the median. D10, D50 and D90 are the values below which 10, 50 and 90 % lie; "
        "particles without a volume are left out of the curve by volume.",
        "share of particle k = (w_1 + … + w_(k−1) + w_k / 2) / (w_1 + … + w_n), w = 1 or V"),
    "classification": _entry(
        "Form classes of the Zingg diagram: Angelidakis et al. (2022) or Zingg (1935).",
        "Each particle gets one of the form classes Flat, Compact, Bladed and Elongated "
        "(Zingg's order), written as form_class in the CSV files with the classification "
        "used. Angelidakis et al. (2022), the default: flat when their flatness is above 0.2, "
        "elongated when their elongation is above 0.2, bladed when both are, compact "
        "otherwise. Zingg (1935): flat when S/I is below 2/3, elongated when I/L is below "
        "2/3, bladed when both are. The two agree for most particles; very flat or very "
        "elongated particles that Zingg's limits call bladed are flat or elongated after "
        "Angelidakis et al. A value on a boundary counts as compact.",
        "flatness = I² / (L S + I²) − S / (L + S); elongation = L S / (L S + I²) − S / (L + S)",
        _BOX, ("angelidakis2022", "zingg1935")),
    "zingg_diagram": _entry(
        "Zingg diagram: S/I across and I/L up, divided into the form classes Flat, Compact, Bladed "
        "and Elongated.",
        "Each particle is a point at S/I (across) and I/L (up), from its principal dimensions "
        "S ≤ I ≤ L. The tinted regions are the four form classes of the chosen "
        "classification: Angelidakis et al. (2022), where the lines are flatness or "
        "elongation 0.2, or Zingg (1935), where the lines are S/I and I/L at 2/3. The class "
        "of each particle in the CSV files follows the Form classes setting of the analysis; "
        "the choice above the diagram only changes the chart. On the Single particle page "
        "both are drawn: Angelidakis et al. tinted with solid lines, Zingg dashed. On the "
        "Scan page the points have the colour and shape of their grain class. Hover over a "
        "point, or focus the chart and use the arrow keys, to read its name, ratios and "
        "class; the table counts the particles of each class. Particles without principal "
        "dimensions are left out.",
        "across: S / I; up: I / L",
        _BOX, ("angelidakis2022", "zingg1935", "shape2021")),
}

# Optional one-line help for result groups. Group names may carry the axes
# method in parentheses, e.g. "Principal dimensions (PCA)": the part before
# " (" is looked up too. A group without an entry simply has no help.
GROUPS: dict[str, str] = {
    "Mesh": "The triangle mesh that is analysed, after preparation.",
    "Size and mass properties":
        "Surface area, volume, centroid and inertia of the material, the cavities "
        "(cavities = keep) and the bounding sphere.",
    "Form, surface-based (independent of the box)":
        "Form indices from the surface itself (the outer surface when cavities are kept); "
        "no bounding box or ellipsoid is needed.",
    "Principal dimensions":
        "Short, intermediate and long dimensions S ≤ I ≤ L, from the bounding box or "
        "equivalent ellipsoid named in the group.",
    "Form from S, I, L":
        "Form indices computed only from the principal dimensions S, I, L; they inherit "
        "their method.",
}


def metric_help(key: str) -> Optional[dict[str, object]]:
    """Help entry of a metric key, or None."""
    return METRICS.get(key)


def control_help(name: str) -> Optional[dict[str, object]]:
    """Help entry of a control name, or None."""
    return CONTROLS.get(name)


def axes_help(method: str) -> Optional[dict[str, object]]:
    """Help entry of a principal-axes method, or None."""
    return AXES_METHODS.get(method)


def group_help(name: str) -> str:
    """One line of help for a result group, or "" if it has none."""
    if name in GROUPS:
        return GROUPS[name]
    return GROUPS.get(name.split(" (", 1)[0], "")


def explanation(entry: dict[str, object], title: str = "",
                extra: Iterable[str] = ()) -> str:
    """Plain-text long explanation of an entry, e.g. for a help window.

    ``extra`` paragraphs go after the definition and before the references.
    """
    parts = [title] if title else []
    parts.append(str(entry["description"]))
    if entry.get("formula"):
        parts.append(f"Formula: {entry['formula']}")
    if entry.get("depends_on"):
        parts.append(f"Depends on: {entry['depends_on']}")
    parts.extend(extra)
    references = [REFERENCES[key] for key in entry.get("references", ())]
    if references:
        parts.append("References:\n" + "\n".join(
            f"- {ref['citation']}" + (f" {ref['url']}" if ref["url"] else "")
            for ref in references))
    return "\n\n".join(parts)


def axes_control_explanation(methods: Iterable[str], title: str = "") -> str:
    """Explanation of the principal-axes control, with one section per method.

    Methods without a help entry are listed by name only.
    """
    sections = []
    for method in methods:
        entry = AXES_METHODS.get(method)
        if entry is None:
            sections.append(method)
            continue
        section = f"{method}: {entry['short']}\n{entry['description']}"
        if entry.get("depends_on"):
            section += f" Depends on: {entry['depends_on']}"
        sections.append(section)
    return explanation(CONTROLS["axes"], title, sections)


def as_dict() -> dict[str, object]:
    """Every help text as JSON-compatible data (served at ``/api/descriptors``)."""
    return {"metrics": METRICS, "controls": CONTROLS, "axes_methods": AXES_METHODS,
            "groups": GROUPS, "references": REFERENCES}
