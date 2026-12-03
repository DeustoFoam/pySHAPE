# Input and result contract

- `analyze_mesh` accepts nonempty `(N, 3)` vertex coordinates and `(M, 3)`
  integer triangle indices. Invalid shapes, non-finite coordinates,
  out-of-range indices, and zero-area meshes raise `ValueError`.
- Indices should be zero-based. One-based MATLAB-style indices are converted
  only when the minimum is 1 and the maximum equals the vertex count.
  Ambiguous arrays must be converted explicitly by the caller.
- Units default to `"as-is"`: coordinates are unchanged and results are in
  the file's own units. `"um"`, `"mm"`, `"cm"`, `"m"`, and `"inch"` declare
  the units of the file; any other value raises `ValueError` (HTTP 422).
- `output_units` (default `"m"`; also `"mm"`, `"um"`, `"cm"`, `"inch"`, or
  `"same"` for the input units) sets the length unit of the results: areas,
  volumes and inertia per unit density follow as its square, cube and fifth
  power. It is ignored for `"as-is"` input. Each metric record carries its
  `unit`, and the CSV export has a `unit` column.
- Results are grouped, in this order, by what they depend on (the `group` of
  each metric record; the interfaces show the same groups):
  1. **Mesh**: vertex and face counts.
  2. **Size and mass properties**: surface area, area of the outer surface
     (`surface_area_outer`), volume, centroid, principal moments of inertia
     I1–I3 (unit density), `n_cavities`, `cavity_volume` and `porosity`
     (values only with `cavities="keep"`), and the diameter of the minimal
     bounding sphere (`bounding_sphere_diameter`: the smallest sphere that
     contains every vertex, computed exactly with Welzl's algorithm; available
     for open meshes too).
  3. **Form, surface-based (independent of the box)**: Wadell sphericity,
     convexity, and the surface orientation tensor indices compactness C,
     flakiness F and elongation E (Orosz et al., 2021) with its eigenvalues
     f1 ≥ f2 ≥ f3.
  4. **Principal dimensions (<method>)**: S, I, L; the group name states the
     `axes` method (PCA box, minimum-volume, minimum-surface-area,
     minimum-edge-sum or axis-aligned box, inertia-equivalent ellipsoid or
     fitted ellipsoid).
  5. **Form from S, I, L (<method>)**: Krumbein sphericity, Zingg ratios S/I
     and I/L, and the Potticary et al. (2015), Kong & Fonseca (2018) and
     Angelidakis et al. (2022) flatness/elongation. They depend on the `axes`
     method; the surface-based group does not.

  `pyshape.analysis.result_groups(axes)` returns the group names in order.
  The 16 results marked `default_selected` (surface area, volume and the form
  indices) are exported when no keys are given.
- `axes="pca"` (default) measures S, I, L on the box aligned with the principal
  directions of the vertices, as SHAPE's `PCA_points` option. These directions
  are not unique for shapes with isotropic vertex covariance (cubes, regular
  tetrahedra, octahedra, icosahedra, spheres), so the box then depends on mesh
  orientation. `axes="min_volume"` uses the minimum-volume oriented bounding box
  (SHAPE's default `minVolume` option; requires SciPy), searched over hull-facet
  normals, hull-edge directions and, for small hulls, directions normal to pairs
  of hull edges. It is orientation-independent but its cost grows roughly
  quadratically with the number of convex-hull vertices (about 1 s for 2,500
  and 12 s for 10,000 hull vertices on a laptop); for very dense meshes use
  a decimated copy or the PCA box.
- `axes="min_surface_area"` and `axes="min_sum_edges"` use the oriented box of
  minimum surface area 2(SI + SL + IL) or minimum S + I + L (SHAPE's
  `minSurfaceArea` and `minSumEdges`; require SciPy). The search is that of the
  minimum-volume box, also started from the minimum-volume box, so it takes
  about twice as long. `axes="aabb"` uses the box aligned with the coordinate
  axes of the file (SHAPE's AABB): it changes when the particle is rotated, so
  it describes the particle only when the particle is aligned with the axes.
- `axes="inertia_ellipsoid"`, `axes="fitted_ellipsoid"` and
  `axes="geometric_ellipsoid"` take S, I, L as the full axes 2c ≤ 2b ≤ 2a of
  an equivalent ellipsoid (`pyshape.ellipsoid`; NumPy only, except the
  geometric fit, which needs SciPy):
  - **inertia-equivalent ellipsoid**: the uniform ellipsoid with the
    particle's volume V and principal moments I1 ≤ I2 ≤ I3,
    a² = 5(I2 + I3 − I1)/(2V), b² = 5(I1 + I3 − I2)/(2V),
    c² = 5(I1 + I2 − I3)/(2V). Unique, rotation-invariant and insensitive to
    vertex density; needs a closed surface. For a cuboid, the ratios equal the
    box ratios; for the Platonic solids, all three lengths are equal.
  - **fitted ellipsoid**: algebraic least-squares fit of a quadric to the
    surface vertices with the constraint A + B + C = 3, as the
    `ellipsoid_fit` routine used by SHAPE, but with each vertex weighted by
    its share of the surface area, and with a check that the result is an
    ellipsoid: otherwise S, I, L and the indices derived from them carry an
    error. At least nine vertices are needed. `fitted_ellipsoid(nodes, faces,
    weighting="none")` reproduces SHAPE's unweighted fit. On angular,
    elongated or flat particles this fit can exaggerate the flatness and
    elongation, change with the meshing, or give a hyperboloid (then S, I, L
    are unavailable): for a 10 × 1 × 1 box, its long semi-axis goes from 25
    to 14 as the mesh is refined.
  - **geometric ellipsoid fit**: the ellipsoid (centre, orientation and three
    positive semi-axes) that minimises the area-weighted mean square distance
    from the surface, measured along the line through its centre, so the
    result is always an ellipsoid. The surface is sampled with points spread
    evenly over every triangle (merged in cells of 1/48 of the particle's
    extent along each principal direction), so a cuboid of 8 vertices and a
    finely meshed one give the same ellipsoid (for the 10 × 1 × 1 box, a
    long semi-axis of 6.52 at every refinement; for a 4 × 2 × 1 box,
    S/I = 0.51, I/L = 0.52). It is rotation-invariant to about 1e-5 (from
    the sampling) and takes typically 20–200 ms per particle.
    `geometric_ellipsoid(nodes, faces)`.

  Ellipsoid axes are not enclosing dimensions: they differ from box dimensions
  by a factor that depends on the shape (the inertia-equivalent ellipsoid of a
  cuboid has axes √(5/3) ≈ 1.29 times its sides), and a thin tip or corner adds
  reach but little material, so the form indices and Zingg classes from them are not directly
  comparable with box-based ones. The equivalent ellipsoid generally does not
  have the particle's volume.
- None of the methods assumes that the particle is at the coordinate
  origin. The boxes are centred on the midpoint of the vertex extents along
  their directions, the inertia-equivalent ellipsoid on the barycentre (volume
  centroid), and the fitted ellipsoids on their fitted centre, which is
  fitted along with the axes and need not be the barycentre.
  `pca_box`, `min_volume_box`, `min_surface_area_box`, `min_sum_edges_box`,
  `aabb_box`, `inertia_ellipsoid`, `fitted_ellipsoid` and
  `geometric_ellipsoid` return the centre
  (`.center`) with the directions; `min_bounding_sphere` returns the centre
  and radius of the bounding sphere. No result depends on
  where the particle is: the tests check this for offsets up to 10⁵ times the
  particle size.
- Closed, orientable mesh shells have their triangle winding corrected
  automatically by `prepare_mesh`, including wholly reversed shells; the original arrays/files
  are not changed. Volume requires nonzero enclosed volume. Open/non-manifold
  meshes are not filled and still report unavailable volume-dependent metrics;
  their `warnings` carry a diagnosis (see "Open meshes and `pyshape-repair`").
- Multi-sphere/multi-component particles are interpreted as a **solid union**:
  overlapping material counts once, and internal surfaces are excluded from
  area and orientation calculations. By default (`cavities="fill"`) nested
  shells are additional solid components, not cavities. Install `.[mesh]` for
  Python-library use; the `web`
  extra already includes the union backend. Missing union support
  raises an explicit dependency error, never a sum-of-volumes fallback.
  Single-shell winding correction remains NumPy-only.
- Boolean unions operate on the supplied triangle surfaces, not fitted ideal
  spheres. Coordinates are normalised during the union to preserve precision
  for micron-scale inputs. Returned mesh counts, PCA estimates, and previews
  describe the union mesh. Self-intersections within a shell are unsupported;
  this is not a general mesh-repair tool.
- **Internal cavities** (`cavities="keep"` in `analyze_mesh`, `analyze_file`,
  `analyze_folder`, `pyshape-batch --cavities keep`, the HTTP API and the
  browser interface): nested closed shells follow the even-odd rule, so a shell
  inside one other shell is a cavity and a shell inside a cavity a solid
  island, whatever their winding in the file. Then:
  - volume, centroid, principal inertia and `surface_area` refer to the
    material (cavity walls included);
  - the form descriptors (Wadell sphericity, convexity, surface orientation
    tensor, principal dimensions and the indices from them) refer to the outer
    envelope, so internal voids do not change the particle's form; Wadell
    sphericity uses the envelope volume and `surface_area_outer`;
  - `n_cavities`, `cavity_volume` (envelope minus material volume) and
    `porosity` (cavity volume / envelope volume) are reported. With the
    default `cavities="fill"` they are unavailable, with the reason.
- **Convex hull** (`convex_hull=True` in `analyze_mesh`, `analyze_file`,
  `analyze_folder`, `pyshape-batch --convex-hull`, the HTTP API and both
  interfaces; requires SciPy): the convex hull of the vertices is analysed
  instead of the particle, as SHAPE's `Convex_hull` particle type. Every
  result refers to the hull (its convexity is 1); comparing it with the
  particle shows how much the concavities change each result. The hull is
  closed also for an open mesh, and has no cavities. CSV files gain the row
  `analysed,convex_hull` after `source_file`. `convex_hull_mesh(nodes)` returns
  the hull's vertices and outward triangles.

  Shells of the same depth that may overlap (e.g. two overlapping voids) are
  merged with Manifold; a solid with separate cavities needs no extra package.
  `pyshape.prepare_solid` returns the material surface, the envelope and the
  cavity-wall flags. A cavity that crosses the outer surface (a shell that
  crosses a shell of the other kind) raises `ValueError`. In the previews,
  cavity walls are orange; they show through the outer surface at the default
  opacity (20 %). `examples/assets/synthetic/` has test particles with
  cavities (`hollow_sphere.stl`, `cube_with_spherical_void.stl`,
  `sphere_with_two_cavities.stl`, `nested_island.stl`).
- Each metric has `key`, `label`, `value`, `group`, `default_selected`,
  `error` and `unit`. Unavailable values are `None` (`null` in JSON), with an
  explanatory error. Missing SciPy affects only convexity. Other unexpected
  computation or loader errors propagate rather than becoming valid results.
- `result.values` maps stable metric keys to numeric values or `None`.
  `result.to_dict()` includes the full metric records, `source_name`,
  `input_units`, `scale_factor`, `axes_method`, `output_units`,
  `output_scale`, `reader`, `reader_version`, `warnings` and `cavities`.
  `source_name` and the reader fields are `None` for array input.
- `result.to_csv()` exports default-selected available results using stable
  metric keys. Pass `keys=[...]` for an explicit selection; unknown,
  unavailable, or empty selections raise `ValueError`.
  `write_csv(path, keys=...)` overwrites the chosen destination.
