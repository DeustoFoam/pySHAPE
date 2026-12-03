# Choosing the settings

Every analysis setting has a default that suits most single particles. This page says
when to change each one and what it costs. The definitions are in
[Result keys](result-keys.md) and the [Input and result contract](results.md); the
[Descriptor guide](descriptors.md) shows several of them in figures. The settings have
the same names in Python (`analyze_file`, `analyze_folder`, `analyze_labels`), on the
command line (`--axes`, `--cavities`, ...) and in the browser pages.

## At a glance

| Case | Units | `axes` | `cavities` | `smoothing` | Other |
| --- | --- | --- | --- | --- | --- |
| One STL from a scanner or CAD | the file's units, e.g. `mm` | `min_volume` | `fill` | 0 | `decimate` only for very dense meshes |
| Many particles (batch) | as above | `pca` for speed, `min_volume` for robust classes | `fill` | 0 | `workers` for several cores |
| DEM clumps, multi-sphere particles | the model's units | `min_volume` or `inertia_ellipsoid` | `fill` (union) | 0 | needs the `mesh` extra |
| Hollow or porous particles | as above | as above | `keep` | 0 | gives `porosity` |
| Grains of a µCT scan | `um` in, `um` out | `min_volume` | `fill` | 0 with `grey` meshing; 20 with `mask` | `min_voxels`, `exclude_border` |
| Coarse meshes (few hundred faces) | as above | a box or `geometric_ellipsoid` | `fill` | 0 | avoid `fitted_ellipsoid` |
| Comparison with SHAPE (MATLAB) | as in SHAPE | `pca` or `min_volume`, as chosen there | `fill` | 0 | `convex_hull=True` for SHAPE's convex-hull type |

The rest of the page explains these choices.

## Units

`units` declares the units of the coordinates in the file (`um`, `mm`, `cm`, `m`,
`inch`); the default `as-is` leaves them unchanged and the results are then in the
file's own units. `output_units` sets the unit of the results (default `m`, or `same` as
the input); areas, volumes and inertia follow as its square, cube and fifth power. The
units never change a dimensionless result (sphericities, ratios, form indices, C, F, E).

- Declare the units whenever they are known: the CSV files then carry them, and results
  from files in different units can be compared.
- Choose output units close to the particle size (`um` for sand grains, `mm` for
  gravel), so that the numbers are readable: a volume of 2e-12 m³ is 2e6 µm³.
- For scans, the voxel size is given in the input units (see [below](#scans)).

## Principal dimensions: `axes`

S, I and L feed the Krumbein sphericity, the Zingg ratios, the flatness and elongation
indices and the form class; the surface-based results (Wadell sphericity, convexity,
C, F, E) do not depend on them.

| `axes` | What | Use it for | Cost | Needs |
| --- | --- | --- | --- | --- |
| `pca` (default) | box along the principal directions of the vertices | quick looks, large batches, SHAPE's `PCA_points` | fastest | NumPy |
| `min_volume` | box of least volume | robust S, I, L and classes; SHAPE's default | slower, grows with the hull | SciPy |
| `min_surface_area`, `min_sum_edges` | box of least area, or least S + I + L | comparison with SHAPE's other options | about twice `min_volume` | SciPy |
| `aabb` | box along the file's axes | particles aligned with the axes, e.g. in a fixed holder | fastest | NumPy |
| `inertia_ellipsoid` | ellipsoid of the same volume and inertia | closed particles; unique, insensitive to the meshing | fast | a closed surface |
| `fitted_ellipsoid` | algebraic fit through the vertices, as SHAPE | comparison with SHAPE's fitted ellipsoid | fast | at least 9 vertices |
| `geometric_ellipsoid` | ellipsoid closest to the surface | an ellipsoid that always exists and hardly depends on the meshing | slower than the algebraic fit | SciPy |

Times for the whole analysis on one core (laptop), which include about 0.04 s for
everything but the box:

| Mesh | `pca`, `aabb`, `inertia_ellipsoid`, `fitted_ellipsoid` | `geometric_ellipsoid` | `min_volume` | `min_surface_area`, `min_sum_edges` |
| --- | --- | --- | --- | --- |
| `rough_particle.stl`, 5120 faces | 0.04 s | 0.06 s | 1.0 s | 2.1 s |
| `case-000005.stl`, 2340 faces | 0.04 s | 0.09 s | 0.3 s | 0.6 s |

**PCA or minimum-volume box?** The PCA box is fast, but the principal directions follow
how the vertices are spread, not the outline, and they are not unique for symmetric
particles: over 400 random orientations of a cube, its PCA box volume ranged from 1.30 to
4.56 ([descriptor guide](descriptors.md#principal-dimensions-boxes)), and for the
Platonic solids S, I, L changed by up to 38 % with the rotation, where the minimum-volume
box gave the same lengths at every rotation ([validation](validation.md#exact-solutions)).
Use `min_volume` for results that are reported or classified, and `pca` when speed matters
more, e.g. a first look at a large batch. For dense meshes the minimum-volume search
grows roughly with the square of the number of convex-hull vertices (about 1 s for 2500
and 12 s for 10 000); see [mesh reduction](#mesh-reduction-decimate).

**Ellipsoids** give axes, not enclosing dimensions, so their ratios and classes are not
directly comparable with box-based ones (the inertia-equivalent ellipsoid of a cuboid is
√(5/3) ≈ 1.29 times its sides). Among them:

- `inertia_ellipsoid` needs no fitting and gives the box ratios for a cuboid; it is the
  first choice for closed particles.
- `fitted_ellipsoid` reproduces SHAPE's fit (with area weights; `fitted_ellipsoid(nodes,
  faces, weighting="none")` in Python is SHAPE's unweighted fit). On angular, elongated
  or flat particles it exaggerates the flatness and elongation, changes with the meshing
  or fails: for a 4 × 2 × 1 cuboid of 98 vertices it gives S/I 0.366 and I/L 0.363, and
  for a rod no ellipsoid at all. Then S, I, L are reported as unavailable, with the reason.
- `geometric_ellipsoid` always gives an ellipsoid, from the faces rather than the vertices:
  0.509 and 0.523 for the same cuboid, and a result for the rod
  ([descriptor guide](descriptors.md#principal-dimensions-ellipsoids)).

## Several shells: `cavities`

A particle made of several closed shells (a clump of spheres, a particle with voids) is
always analysed as one solid: overlapping material counts once, and internal surfaces
are left out.

- `fill` (default): every shell is solid. Use it for clumps and multi-sphere particles,
  and whenever the shells do not represent voids. Overlapping shells are united with
  Manifold, which comes with the `mesh` and `web` extras (not yet on Python 3.15; see
  [troubleshooting](troubleshooting.md#python-315-and-particles-of-several-shells)).
- `keep`: a shell inside another is a cavity (even-odd rule). Volume, inertia and surface
  area refer to the material, while the form results refer to the outer envelope, so
  voids do not change the form; `n_cavities`, `cavity_volume` and `porosity` are reported.
  Use it for hollow or porous particles.

## The convex hull: `convex_hull`

`convex_hull=True` analyses the convex hull of the vertices instead of the particle, as
SHAPE's `Convex_hull` particle type; every result then refers to the hull (convexity 1).
Analyse a particle both ways to see how much its concavities change each result. It
needs SciPy, and it gives a closed solid also for an open mesh. For the particle itself,
leave it off.

## Form classes: `classification`

The Zingg diagram is divided by one of two schemes
([descriptor guide](descriptors.md#zingg-diagram-and-form-classes)):

- `angelidakis` (default): Angelidakis et al. (2022), flatness and elongation at 0.2;
- `zingg`: Zingg (1935), S/I and I/L at 2/3.

The compact classes nearly coincide; flat and elongated particles can differ, e.g. a
3:2:1 ellipsoid is flat by Angelidakis et al. and bladed by Zingg. Use the scheme of the
work you compare with. The setting changes only the form class (`result.form_class`, the
CSV files, the diagram), not S/I, I/L or the indices.

## Terraced meshes: `smoothing`

`smoothing=N` applies N passes of Taubin smoothing to the mesh before the analysis. It
removes the terraces of meshes built from voxels while keeping the volume almost
unchanged. Exported STL files are not smoothed.

- Meshes from voxels (a labelled image, STL files built from voxel faces): 20 passes.
  In the voxel study, the mask with 20 passes had its surface area within 2.7 % at 30
  voxels across and 0.8 % at 100, against +9 % without
  ([validation](validation.md#meshing-voxels)).
- Smooth meshes (scanners, CAD, DEM): 0.
- Grains of a scan meshed with `grey`: 0, the surface is already smooth.

Many more passes start to change the volume. Compare only results smoothed the same way;
the smoothing is recorded in every result.

## Mesh reduction: `decimate`

`decimate=N` reduces a mesh with more than N faces to about N by quadric edge collapse,
then corrects it to the volume, centroid and inertia of the full mesh. It is an advanced
option, off by default (0); the Simplify page and `simplify_mesh` give the reduced mesh
itself and compare the results (a separate guide to mesh reduction explains them).

- It pays off for dense, smooth meshes whose vertices all lie on the convex hull (e.g.
  laser scans), for which the minimal boxes are slow: reducing 600 068 faces to 10 000
  took about 8 s, and 84 360 to 5000 about 1 s.
- It does not pay off for meshes of voxelised convex grains: their minimal boxes are
  found quickly anyway.
- The surface area, and every result that uses it (sphericities, C, F, E), then depends
  on N, so the result carries a warning. With the correction that `decimate` applies,
  every particle of the validation kept its volume and S, I, L within the tolerances
  (1 % and 2 %) down to 500 faces ([validation](validation.md#reducing-meshes)). Compare
  only results reduced to the same N.

## Scans

For grains of a labelled image or a segmented µCT scan (`analyze_labels`,
`pyshape-voxel`, the Scan page); how the segmentation works is in [µCT scans](scans.md),
and the [tutorial](tutorial-scan.md) goes through every setting on a small scan.

**Voxel size.** Always given: one value for cubic voxels, or the XY pixel size and the Z
spacing. It is never read from the files, so check it against the scanner's report;
every length scales with it, areas with its square and volumes with its cube. Give it in
the input units (`units="um"` for a size in micrometres).

**Meshing** (`meshing=`):

| Meshing | Use it for | Reliable from |
| --- | --- | --- |
| `grey` | a scan segmented by pySHAPE: the most accurate | 20 voxels across |
| `mask` with `smoothing=20` | a labelled image without its scan | 30 voxels across |
| `mask` (default) | the grains exactly as labelled, e.g. to compare with another program; area about 9 % too large | 50 voxels across |
| `blur` | comparison only: it shrinks small grains | 30 voxels across |

"Reliable from" is the size (the diameter of the sphere of equal voxel volume) from which
the volume was within 2 % and S, I, L within 5 % in the
[validation study](validation.md#meshing-voxels); smaller grains get a warning.

**Minimum grain size** (`min_voxels`). Grains with fewer voxels are skipped. A sphere 20
voxels across has about 4200 voxels, 30 voxels across about 14 100, 50 voxels across
about 65 400; setting `min_voxels` near the reliable size of the meshing keeps only grains
that can be measured, while a small value (e.g. 50, as in the tutorial) keeps everything
but noise.

**Grains cut by the border** (`exclude_border`). A grain that touches the border of the
image or region is truncated, so its size and form are wrong. Leave such grains out
(`exclude_border=True`, `--exclude-border`, or *Leave out grains cut by the region
border* on the Scan page) for statistics; when they are kept, their results record
`touches_border` and carry a warning.

**Separating touching grains** (`split`, `h`). The watershed starts a grain at each
maximum of the distance map that rises at least `h` voxels above its surroundings
(default 4; the tutorial uses 2 for its small, touching grains). Too small a value splits
elongated or angular grains, too large a value merges touching ones: check the grain
outlines on the preview of the Scan page before analysing. `split="none"` keeps each
connected region as one grain. For difficult scans (low contrast, large contacts), segment
with a dedicated program and analyse the labelled image.

**Noise** (`smooth_sigma`, `min_region`). A Gaussian filter of 0.5 to 1 voxel (default 1)
reduces noise before the threshold; larger values round small features. Specks and holes
smaller than `min_region` voxels (default 64) are removed or filled.

## Comparing with SHAPE

pySHAPE follows SHAPE's definitions. On the same meshes, the surface-based results and
the PCA box with the indices from it agree with SHAPE to 5e-12; the minimum-volume box
differs by up to 0.3 % in S, I, L, as the two programs search for it differently
([validation](validation.md#comparison-with-the-original-shape)). To compare:

- use the same `axes` as in SHAPE (`pca` for `PCA_points`, `min_volume` for `minVolume`,
  `min_surface_area` for `minSurfaceArea`, `min_sum_edges` for `minSumEdges`, `aabb` for
  AABB, `fitted_ellipsoid` for the ellipsoid fitted by Petrov's `ellipsoid_fit`, which
  SHAPE uses);
- `convex_hull=True` for SHAPE's `Convex_hull` particle type;
- keep `smoothing` and `decimate` at 0.
