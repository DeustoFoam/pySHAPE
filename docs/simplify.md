# Mesh reduction and the Simplify page

Meshes from high-resolution scans can have hundreds of thousands of faces. pySHAPE
can reduce such a mesh to a chosen number of faces, either to speed up the analysis
or to obtain a lighter mesh for another program (e.g. a DEM simulation), while
keeping the volume, centroid and inertia of the full mesh exactly. This page explains
when that is worth it, how the reduction works, what it changes, and how to use it
from Python, the command line and the browser interface.

## When to reduce a mesh

- **To speed up the analysis of dense, smooth meshes**, e.g. laser scans, whose
  vertices all lie on the convex hull. The minimum-volume box and the other optimal
  boxes (`axes="min_volume"`, `"min_surface_area"`, `"min_sum_edges"`) then take much
  longer than linearly in the number of hull vertices, and reducing the mesh first
  pays off.
- **Not for meshes built from voxels** of convex grains (e.g. the grains of a µCT
  scan): their terraced hulls have edges in few directions, so the box is found
  quickly anyway, and the reduction takes about as long as it saves.
- **To obtain a lighter mesh** of the particle, e.g. for DEM, with the same volume,
  centroid and principal moments of inertia as the scanned one.

The reduction itself is fast: about 8 s from 600 068 to 10 000 faces and about 1 s
from 84 360 to 5000 faces, in one process.

## How it works

The reduction is a quadric edge collapse (Garland and Heckbert, 1997): an edge is
collapsed into the point that minimises the sum of the squared distances to the
planes of the original faces around it, the cheapest edges first. Instead of one
edge at a time, `pySHAPE` collapses many independent edges per round (edges two
edges apart from each other, so that no two share a face or a neighbour), which
makes it fast in NumPy alone. A collapse is refused when it would:

- change the topology (the two end points must share exactly two neighbours), so a
  closed mesh stays closed and consistently oriented;
- turn a remaining face over;
- move a vertex of an open boundary or of a non-manifold edge: those edges are kept.

The reduction stops at the target (up to a few faces below it, since each collapse
removes two faces) or earlier, when no edge can be collapsed any more. The same input
always gives the same mesh.

**Keeping volume, centroid and inertia exactly.** After the reduction, the vertices
can be moved slightly along the surface normals, by a smooth polynomial of position
(of degree 0, 1 and 2 for the volume, the centroid and the inertia tensor), found by
Newton iterations on the exact moments of the mesh (`match_properties`). The reduced
mesh then has the volume, the centroid and the inertia tensor (so the principal
moments and axes, and the inertia-equivalent ellipsoid) of the full mesh, to about
1e-12. On an ellipsoid or a sphere, volume and inertia change together and are
matched to about 1e-5 only. If the reduction changed the shape too much (the
correction would move the surface by more than 5 % of the particle size, or leave an
error above 1e-4), the mesh is left uncorrected and the result says why. The surface
area is never corrected.

**Limiting the surface error.** The error of a collapse is the root mean square
distance, weighted by area, from the new vertex to the planes of the original faces
around the collapsed edge. With `max_error` (in the units of the mesh), collapses
above it are refused: the reduction may then stop above the target, and fine details
stay.

## What changes with the face count

The volume, centroid and inertia are kept, and the dimensions S, I, L change little.
The surface area, and every descriptor that uses it, depends on the face count:
the sphericities, the roughness and the surface orientation tensor (C, F, E). A
result computed on a reduced mesh therefore carries a warning; compare only results
reduced in the same way.

`validation/simplify_study.py` reduced five fine meshes (a sphere, a 3:2:1 ellipsoid
and an ellipsoid with bumps, all of 81 920 faces, and two voxel meshes of about 80
voxels across, of 73 776 and 65 056 faces) to 50 000 down to 200 faces. The largest
errors over the five particles were:

| Faces | Volume, no correction | Volume, corrected | Surface area, smooth meshes | Surface area, voxel meshes | S, I, L (PCA box), corrected |
| --- | --- | --- | --- | --- | --- |
| 5000 | −0.13 % | exact | ≤ 0.1 % | −4 to −5 % | 0.74 % |
| 1000 | −0.99 % | exact | ≤ 0.3 % | −7 to −8 % | 1.2 % |
| 500 | −1.7 % | exact | ≤ 0.5 % | −7 to −8 % | 1.2 % |

With the tolerances of the study (volume 1 %, S, I, L 2 %), every particle passes
down to 1000 faces without the correction and down to 500 with it. The surface area
of the voxel meshes falls by several per cent, with or without the correction, as the
terraces of the voxels disappear; that of the smooth meshes changes by less than 1 %
down to 500 faces.
At 200 faces the correction of the ellipsoid was refused (the shape had changed too
much), and S, I, L change by up to 2.8 %. The study, its tolerances and the other
benchmarks are summarised in [Validation](validation.md#reducing-meshes); the
results are in
[`validation/results/simplify_faces.csv`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/results/simplify_faces.csv).

## In Python

`simplify_mesh(nodes, faces, target_faces, preserve=..., max_error=...)` returns the
reduced mesh and how it was reduced (`Simplification`); `analyze_file` and
`analyze_mesh` take `decimate=N` to reduce a mesh with more than N faces before the
analysis, keeping its volume, centroid and inertia:

```python
from pyshape import analyze_file, load_geometry, simplify_mesh, write_stl

geometry = load_geometry("particle.stl")      # a 3:2:1 ellipsoid of 5120 faces
reduced = simplify_mesh(geometry.nodes, geometry.faces, 500,
                        preserve=("volume", "centroid", "inertia"))
print(reduced.faces_before, "->", len(reduced.faces), "faces in", reduced.rounds, "rounds")
print("kept:", reduced.preserved, "to a relative error of", reduced.correction_residual)
write_stl("particle_500.stl", reduced.nodes, reduced.faces)

full = analyze_file("particle.stl")
fast = analyze_file("particle.stl", decimate=500)   # reduced before the analysis
for key in ("volume", "surface_area", "axis_L"):
    print(key, full.values[key], fast.values[key])
print(fast.warnings[0])                              # the area depends on the face count
```

For this ellipsoid the mesh is reduced from 5120 to 500 faces in 17 rounds, with the
volume, centroid and inertia kept to a relative error of 1.6e-6 (volume and inertia
together, on an ellipsoid); the surface area grows by 0.30 % and L by 0.25 %.

- `preserve` takes any of `"volume"`, `"centroid"` and `"inertia"`; it needs a
  closed mesh. A mesh of several shells (nested, overlapping, or wound
  inconsistently) should first be prepared with `prepare_solid`, as `analyze_mesh`
  and the Simplify page do, so that the properties kept are those of the analysed
  solid.
- `reduced.correction_note` says why a correction was not applied;
  `reduced.max_collapse_error` gives the largest collapse error made.
- `match_properties(nodes, faces, reference_nodes, reference_faces, preserve)` applies
  the correction to any closed mesh with the same topology, e.g. one reduced by
  another program.
- The result of `analyze_file(..., decimate=N)` records the reduction
  (`decimate`, `decimated_from`, `decimation_kept`, and a `decimation` row in the
  CSV file).

The full signatures are in the [Python API](python-api.md#simplify_mesh).

## On the command line

`pyshape-batch --decimate N` reduces each mesh with more than N faces to about N
faces before the analysis, keeping volume, centroid and inertia; the files are not
changed:

```bash
pyshape-batch scans/ --units mm --axes min_volume --decimate 10000
```

## In the browser interface

On the **Single particle** and **Batch** pages, the same option is under
**More options**: *Reduce to this many faces before the analysis (0: off)*. The
preview then shows the reduced surface, and the Batch settings file records it.

The **Simplify** page (`/simplify`) offers every setting, shows the full and the
reduced mesh side by side, compares their results, and lets you download the reduced
meshes. Choose a folder of meshes (optionally with subfolders) or several files and
their units, then set:

- **Target number of faces**;
- **Keep exactly**: volume, centroid and inertia (all three by default);
- under **More options**, the **Largest surface error** (file units; empty: no limit);
- under **Comparison**, the principal-dimension method and the output units used to
  analyse both meshes.

![The Reduction and Comparison settings of the Simplify page: target number of faces 500, volume, centroid and inertia kept, no limit on the surface error](images/guide-simplify-settings.png)

**Simplify** sends the files one after the other: each mesh is prepared as for the
analysis (shells oriented, overlapping or nested shells united), reduced, and both the
full and the reduced mesh are analysed with the same settings. The table shows, for
each file, the faces before and after, the properties kept, and the error of the
volume, the surface area and S, I, L. Click a row to see both meshes; they turn
together, and **Reduced mesh (STL)** downloads the reduced mesh, in the units of the
uploaded file.

![Three synthetic particles reduced to 500 faces: the table of errors, and the full and the reduced 3:2:1 ellipsoid side by side](images/guide-simplify-results.png)

Below the meshes, **Results of both meshes** lists every result of the full and the
reduced mesh with its error: relative (reduced / full − 1) for results with a unit,
except the centroid, and the difference for dimensionless results and the centroid.

![The comparison of the 3:2:1 ellipsoid: 5120 to 500 faces in 17 rounds, the volume and centroid unchanged, the principal moments within 0.004 %, the surface area +0.30 %](images/guide-simplify-comparison.png)

**Download all (.zip)** holds each reduced mesh as STL (in the units of its file and
in the same subfolder), `simplify_summary.csv` (one row per file),
`simplify_comparison.csv` (every result of both meshes) and `pyshape_settings.txt`.
The same is available to other programs as `POST /api/simplify`; see
[Browser interface and HTTP API](http-api.md) and [HTTP endpoints](http-endpoints.md).

The pictures are made by `python tools/capture_screenshots.py guide`, which also
prints the values shown.
