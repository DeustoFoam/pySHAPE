# Coming from SHAPE

pySHAPE extends [SHAPE](https://github.com/vsangelidakis/SHAPE), the MATLAB toolbox of
Angelidakis, Nadimi and Utili (2021, <https://doi.org/10.1016/j.cpc.2021.107983>), to
Python. It follows SHAPE's definitions of the form descriptors, so a SHAPE user finds the
same results under other names. This page maps SHAPE's workflow, options and results to
pySHAPE, lists what each program has that the other lacks, and says where the defaults
and conventions differ. It refers to the SHAPE code on GitHub (commit `b73f87e`, March
2026) and its default `examples/options.mat`.

## The workflow side by side

In SHAPE, a script adds the folders to the path, loads `options.mat`, reads each particle
and builds a `Particle` object, whose properties hold the results. In pySHAPE, one call
reads, analyses and returns the results; the same analysis is available on the command
line and in the browser interface (`pyshape-web`).

| Step | SHAPE (MATLAB) | pySHAPE, Python | Command line | Browser |
| --- | --- | --- | --- | --- |
| Settings | `load('options.mat')`, then edit `options` | keyword arguments (`axes=`, `convex_hull=`, ...) | options (`--axes`, ...) | settings of each page |
| One surface mesh | `[P,F]=stlRead(f); p=Particle(P,F,[],[],options)` | `analyze_file(f)` | | Single particle page |
| Arrays | `Particle(P,F,[],[],options)` | `analyze_mesh(nodes, faces)` | | |
| Tetrahedral mesh | `Particle(P,T,[],[],options)`, `T` with 4 columns | `analyze_file("p.msh")`, or `tetra_boundary(points, tetrahedra)` | `pyshape-batch` | Single particle page |
| Point cloud | `Particle(P,[],[],[],options)` | `analyze_file("p.xyz")`, or `point_cloud_surface(points)` | `pyshape-batch` | Single particle page |
| A folder of particles | a loop over `dir(...)` (Example 4) | `analyze_folder(folder)` | `pyshape-batch folder` | Batch page |
| Labelled 3D image | a loop over the labels, `Particle([],[],Vox,[],options)` for each | `analyze_labels(labels, voxel_size)` | `pyshape-voxel labels.tif --voxel-size ...` | Scan page |
| Greyscale µCT scan | (segment elsewhere first) | `segment_volume(...)`, then `analyze_labels` | `pyshape-voxel scan/ --class ...` | Scan page |
| Simplification | `options.Simplify.numFaces=[...]; p.Simplify(options)` | `simplify_mesh(nodes, faces, n)` | `pyshape-batch --decimate n` (before the analysis) | Simplify page |
| Roughness of a height map | `Particle(P,F,[],Texture,options)` | `roughness_functions(z, dx, dy)` | | |
| Results | properties of `p.Original`, `p.Convex_hull`, `p.Faces_No_n` | `result.values[key]`, CSV, JSON | CSV files | table, CSV, charts |
| Keep the results | `save('file.mat', 'particleContainer')` | `result.write_csv(...)`, `result.to_dict()` | CSV files and `pyshape_settings.txt` | CSV files, zip |
| Look at the particle | `plotMesh(p.Original, ...)` | | | preview of the Single particle and Simplify pages |

SHAPE's simple example (a surface mesh, characterised with the minimum-volume box, and
its convex hull) reads in pySHAPE:

```python
from pyshape import analyze_file

particle = analyze_file("particle.stl", axes="min_volume")   # p.Original
hull = analyze_file("particle.stl", axes="min_volume",
                    convex_hull=True)                         # p.Convex_hull
v = particle.values
print(v["volume"], v["surface_area"], v["convexity"], v["sphericity_wadell"])
print(v["axis_S"], v["axis_I"], v["axis_L"], v["zingg_SI"], v["zingg_IL"])
print(particle.form_class, hull.values["convexity"])          # flat, 1.0 (to round-off)
```

and SHAPE's Example 4 (every particle of a folder):

```python
from pyshape import analyze_folder

batch = analyze_folder("particles", axes="min_volume", write_csv=False)
for item in batch.items:
    print(item.path.name, item.result.values["sphericity_wadell"], item.result.form_class)
```

The Python functions are described in [Analysing particles](analysis.md) and the
[Python API](python-api.md), the commands in [Command-line tools](cli.md), and the
browser pages in the [tutorials](tutorial-particles.md).

## Options

The fields of SHAPE's `options` structure, with their values in `examples/options.mat`,
and the pySHAPE settings that correspond to them:

| SHAPE option (default) | pySHAPE |
| --- | --- |
| `Auxiliary_Geometries.OBB.method` (`minVolume`) | `axes`: `min_volume`; `minSurfaceArea` is `min_surface_area`, `minSumEdges` is `min_sum_edges`, `PCA_points` is `pca`. The default is `pca` ([below](#defaults-and-conventions)). |
| `Auxiliary_Geometries.OBB.points` (`Voxel_points`) | The PCA box uses the surface vertices, as `Surface_points`; `Tetrahedra_points` and `Voxel_points` have no equivalent. |
| `useConvexHull` (`true`) | `convex_hull=True` analyses the convex hull instead of the particle, in a second call. The convexity is always computed. |
| `meshcheckrepair` (`true`) | No repair during the analysis. `pyshape-repair` closes small gaps in a separate step and writes a new file ([open meshes](open-meshes.md)). |
| `Mesh.reconstructPointCloudMethod` (`Crust`) | Only the convex hull of the points, as SHAPE's `Delaunay` ([input formats](formats.md#tetrahedral-meshes-and-point-clouds)). |
| `Mesh.Voxelated_Image.div` (100) | None: pySHAPE does not voxelise meshes. |
| `Mesh.surf2mesh.maxvol` (10000) | None: volume and inertia come from the closed surface, without a tetrahedral mesh. |
| `Simplify.numFaces` (`[200 175]`) | `simplify_mesh(nodes, faces, n)`, the Simplify page, or `decimate=n` before the analysis ([mesh reduction](simplify.md)). |
| `warning` (`off`) | None: the warnings of each particle are always in `result.warnings` and the CSV files. |

pySHAPE has settings that SHAPE does not: `units` and `output_units`, `cavities`,
`classification`, `smoothing` and, for scans, the meshing, segmentation and grain
settings. [Choosing the settings](settings.md) explains each one.

## Results

SHAPE stores the results in the properties of a particle type (`p.Original`,
`p.Convex_hull`, `p.Faces_No_n`); pySHAPE gives each result a key
([Result keys](result-keys.md)). Below, `G` is `Geometrical_features`, `F` is
`Morphological_features.Form` and `X` is `Form_indices_obb` or `Form_indices_eli`.

| SHAPE | pySHAPE key or function |
| --- | --- |
| `G.Volume`, `G.Surface_area` | `volume`, `surface_area` |
| `G.Centroid` | `centroid_x`, `centroid_y`, `centroid_z` |
| `G.Principal_inertia_tensor` (diagonal) | `inertia_I1`, `inertia_I2`, `inertia_I3` (per unit density, I1 ≤ I2 ≤ I3) |
| `G.Volume_CH` | `volume` of the analysis with `convex_hull=True` |
| `G.S_obb`, `G.I_obb`, `G.L_obb` | `axis_S`, `axis_I`, `axis_L` with a box as `axes` |
| `G.S_eli`, `G.I_eli`, `G.L_eli` | `axis_S`, `axis_I`, `axis_L` with `axes="fitted_ellipsoid"` |
| `F.Convexity` | `convexity` |
| `F.Sphericity_Wadell` | `sphericity_wadell` |
| `F.Form_indices_sot.Compactness`, `.Flatness`, `.Elongation` | `orientation_C`, `orientation_F` (called flakiness), `orientation_E` |
| `X.Intercept_Sphericity_Krumbein` | `sphericity_krumbein` |
| `X.Flatness_Potticary_et_al_2015`, `X.Elongation_Potticary_et_al_2015` | `potticary_flatness`, `potticary_elongation` |
| `X.Flatness_Kong_and_Fonseca_2018`, `X.Elongation_Kong_and_Fonseca_2018` | `kongfonseca_flatness`, `kongfonseca_elongation` |
| `X.Flatness_Angelidakis_et_al_2021`, `X.Elongation_Angelidakis_et_al_2021` | `angelidakis_flatness`, `angelidakis_elongation` (Angelidakis et al., 2022) |
| `X.Zingg_S_over_I`, `X.Zingg_I_over_L` | `zingg_SI`, `zingg_IL` |
| `Auxiliary_geometries.Minimal_bounding_sphere.radius` | `bounding_sphere_diameter` (twice the radius); `min_bounding_sphere(nodes)` |
| `Auxiliary_geometries.OBB` | `pca_box(nodes)`, `min_volume_box(nodes)`, `min_surface_area_box(nodes)`, `min_sum_edges_box(nodes)`: lengths, directions, centre |
| `Auxiliary_geometries.AABB` | `aabb_box(nodes)`, or `axes="aabb"` |
| `Auxiliary_geometries.Fitted_ellipsoid` | `fitted_ellipsoid(nodes, faces)`: semi-axes a ≥ b ≥ c, directions, centre |
| `Auxiliary_geometries.Maximal_inscribed_sphere` | none |
| `Morphological_features.Roughness.Sq`, `.Sa`, `.Sdq`, `.Sku`, `.Ssk` | `sq`, `sa`, `sdq`, `sku`, `ssk`, or `roughness_functions(z, dx, dy)` |

SHAPE computes the indices from S, I, L twice, for the oriented box and for the fitted
ellipsoid. pySHAPE computes them for one method per analysis (`axes`); analyse twice to
get both. Every pySHAPE result also has a form class (`result.form_class`), which SHAPE
does not compute.

SHAPE's functions have Python ports with the same arguments, for scripts that call them
directly: `form_functions_1(surface_area, volume, volume_convex_hull)` (convexity and
Wadell sphericity), `form_functions_2(S, I, L)` (Krumbein sphericity, the Potticary et
al. and Kong and Fonseca indices and the Zingg ratios; the Angelidakis et al. indices are
in `form_parameters_angelidakis_et_al`), `surface_orientation_tensor(nodes, faces)`,
`volume_centroid_inertia_tensor(nodes, tetrahedra)` and `roughness_functions(z, dx, dy)`.
Faces and tetrahedra may be numbered from 1, as in MATLAB: they are converted when the
smallest index is 1 and the largest equals the number of vertices.

```python
import numpy as np
from pyshape import form_functions_2, roughness_functions

spK, flP, elP, flK, elK, SI, IL = form_functions_2(1.0, 2.0, 4.0)   # S, I, L
z = np.random.default_rng(0).normal(scale=1e-3, size=(64, 64))      # Texture.z
sq, sa, sdq, sku, ssk = roughness_functions(z, 1e-2, 1e-2)          # Texture.dx, Texture.dy
```

## Defaults and conventions

| | SHAPE | pySHAPE |
| --- | --- | --- |
| Box for S, I, L | minimum volume (`options.mat`) | PCA box (`axes="pca"`); `min_volume` for reported results ([settings](settings.md#principal-dimensions-axes)) |
| Units | none: the coordinates of the file; scans scaled by the voxel size | the file's units by default (`units="as-is"`); declared units are converted to `output_units` ([settings](settings.md#units)) |
| Volume and inertia | from a tetrahedral mesh (TetGen through iso2mesh) | from the closed surface; the same to round-off ([validation](validation.md#comparison-with-the-original-shape)) |
| Mesh repair | in the analysis, by default (`meshcheckrepair`) | never in the analysis; open meshes give the results that need no volume, with a diagnosis |
| Point clouds | Crust reconstruction by default | convex hull, with a warning |
| Fitted ellipsoid | Petrov's `ellipsoid_fit`, unweighted, the quadric not checked | the same fit with area weights, and S, I, L unavailable when the quadric is not an ellipsoid; `fitted_ellipsoid(nodes, faces, weighting="none")` is SHAPE's fit |
| Bounding sphere | radius | diameter |
| Form classes | none | Angelidakis et al. (2022) by default, or Zingg (1935) |
| Zingg diagram | not drawn | S/I across and I/L up, as Angelidakis et al. (2022, Fig. 6) |
| Indices | numbered from 1 | numbered from 0 (1-based arrays converted when unambiguous) |

Points to watch:

- **The PCA box.** SHAPE's `PCA_points` with the default `Voxel_points` uses the
  voxels of a voxelised copy of the particle; pySHAPE's `pca` uses the surface vertices,
  as `Surface_points`. For symmetric particles (cubes, Platonic solids, spheres) the
  principal directions are not unique and the PCA box depends on the orientation, in
  both programs ([descriptor guide](descriptors.md#principal-dimensions-boxes)).
- **The minimum-volume box.** SHAPE uses Korsawe's `minboundbox`; pySHAPE searches
  directions given by the convex hull and refines the best ones. Both are heuristics and
  can differ slightly (up to 0.3 % in S, I, L on the validation set).
- **Ellipsoids.** Besides the algebraic fit, pySHAPE has a geometric fit
  (`axes="geometric_ellipsoid"`), which always gives an ellipsoid and hardly depends on
  the meshing, and the inertia-equivalent ellipsoid (`axes="inertia_ellipsoid"`). On
  angular, flat or elongated particles the algebraic fit exaggerates the flatness and
  elongation or gives a hyperboloid: for a 4 × 2 × 1 cuboid of 98 vertices it gives S/I
  0.366 and I/L 0.363, the geometric fit 0.509 and 0.523
  ([descriptor guide](descriptors.md#principal-dimensions-ellipsoids)).
- **Surface orientation tensor.** SHAPE calls F flatness; pySHAPE calls it flakiness,
  as Orosz et al. (2021, <https://doi.org/10.1016/j.powtec.2021.08.054>), to tell it from
  the flatness indices from S, I, L. The formulas are the same.
- **Angelidakis et al. indices.** SHAPE labels them 2021; the paper is Angelidakis et al.
  (2022), Powder Technology 396, 689–695. The formulas are the same.
- **Zingg diagram.** It is also drawn the other way round (I/L across, S/I up), as by
  pySHAPE before 0.3.1. pySHAPE draws S/I across and I/L up, as Angelidakis et al.
  (2022): flat particles top left, compact top right, bladed bottom left, elongated
  bottom right ([descriptor guide](descriptors.md#zingg-diagram-and-form-classes)).

## What pySHAPE adds

- Other input formats: OBJ, PLY, OFF, GLB, 3MF and DAE (with trimesh), Gmsh, Abaqus,
  TetGen and medit tetrahedral meshes, `.xyz` and `.pts` point clouds
  ([input formats](formats.md)).
- Particles of several overlapping components (multi-sphere clumps) analysed as their
  solid union, and nested shells as cavities, with `porosity`
  ([settings](settings.md#several-shells-cavities)).
- Units of the input and of the results.
- The inertia-equivalent and the geometric ellipsoid, and checks on the algebraic fit.
- Form classes after Angelidakis et al. (2022) or Zingg (1935), and the Zingg diagram.
- The diagnosis of open meshes and the repair of small gaps as a separate step
  ([open meshes](open-meshes.md)).
- Segmentation of greyscale µCT scans, in blocks for scans larger than the memory, and
  meshing of each grain from its label or from the grey values ([scans](scans.md)).
- Mesh reduction that keeps the volume, centroid and inertia of the full mesh exactly
  ([mesh reduction](simplify.md)).
- Taubin smoothing of terraced meshes before the analysis.
- Results as CSV and JSON with stable keys, histograms and cumulative curves (D10, D50,
  D90), and a browser interface with an HTTP API ([browser interface](http-api.md)).
- Unit tests and continuous integration, and the validation of [Validation](validation.md).

## What SHAPE has that pySHAPE lacks

- **Non-convex surfaces from point clouds.** SHAPE reconstructs them with the Crust
  algorithm (`MyRobustCrust`). pySHAPE closes a point cloud with its convex hull, so a
  non-convex particle loses its concavities; reconstruct its surface with another tool
  (or SHAPE) and analyse the mesh.
- **The maximal inscribed sphere**, which SHAPE takes from the distance transform of a
  voxelised copy of the particle.
- **PCA boxes of tetrahedra or voxel points** (`Tetrahedra_points`, `Voxel_points`).
- **Repair inside the analysis**: SHAPE's `meshcheckrepair` removes duplicate vertices
  and self-intersections and fills holes (meshfix). `pyshape-repair` only closes small
  gaps and fills no holes.
- **Tetrahedral and voxel representations** of each particle (`Mesh.Tetrahedral_mesh`,
  `Mesh.Voxelated_image`), and simplified particles built on the convex hull
  (`Simplify` with `useConvexHull`).
- **MATLAB objects** that keep every representation and result of a particle in one
  `.mat` file.

Neither program computes roundness, angularity or curvature (SHAPE has a `Roundness`
property, which its code does not fill), and neither writes particles in the input
formats of DEM or FEM solvers. Roughness is in both only as functions of a measured height
map; pySHAPE does not derive it from the particle mesh.

## How the two were compared

33 particles (Platonic solids, a sphere and ellipsoids, a torus, multi-sphere particles
and 20 random irregular particles) were analysed by pySHAPE and by SHAPE in MATLAB on the
same meshes, with SHAPE's repair and convex hull off and the PCA box of the surface
points:

- surface area, volume, inertia, Wadell sphericity, convexity and C, F, E, and the PCA
  box with the indices from it, agree to 5e-12 (relative);
- the minimum-volume box differs by up to 0.3 % in S, I, L, and the flatness and
  elongation from it by up to 3.8 %, as the two programs search for the box differently.

The fitted ellipsoid was not part of this comparison; the tests check that the
unweighted fit (`weighting="none"`) recovers an exact ellipsoid. The scripts and the
tables are in [Validation](validation.md#comparison-with-the-original-shape) and
[`validation/README.md`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md#cross-validation-against-the-original-matlab-shape).
To compare your own particles, follow
[Comparing with SHAPE](settings.md#comparing-with-shape).

## Using both

The two programs can share files. A surface reconstructed or simplified in SHAPE can be
written as STL (`stlWrite` of SHAPE's `lib/stlTools`) and analysed in pySHAPE, alone or
in batch; a mesh reduced or exported by pySHAPE (`write_stl`, the grain meshes of the
Scan page) can be read by SHAPE's `stlRead`. When you report results from either, cite
SHAPE ([citation](citation.md)).
