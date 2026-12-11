# Input formats
## Reading STL files

STL files are always read by pySHAPE's own ASCII/binary parser, which needs no
extra package. A file is binary when its size is exactly 84 + 50 × the
triangle count of its header (even if the header starts with `solid`),
otherwise ASCII; duplicate vertices are merged after rounding to 12 decimals
and kept in order of first appearance. A binary file whose size does not
match its triangle count is rejected with the exact reason, and NaN or
infinite coordinates are an error.

If the parser rejects a file and trimesh is installed, trimesh is tried. The
result then says so: every result of a file records its reader,

```python
from pyshape import analyze_file

result = analyze_file("particle.stl")
result.reader          # "builtin-stl", "builtin-volume-mesh", "builtin-point-cloud",
                       # "trimesh" (other formats) or "trimesh-fallback"
result.reader_version  # trimesh version when trimesh read the file, else None
result.warnings        # e.g. why the built-in parser rejected the file
```

and CSV files carry the rows `reader`, `reader_version` (when trimesh was used)
and `warning`, after `source_file`. The interfaces show the reader and the
warning. `analyze_file(..., strict_stl=True)`, `load_geometry(...,
strict_stl=True)` and `pyshape-batch --strict-stl` disable the fallback and
raise the parser's error instead. Other formats read by trimesh give no
warning.

## Tetrahedral meshes and point clouds

As in the original SHAPE, a particle can also be given as a tetrahedral mesh
or as a point cloud. Both are read by built-in readers (no extra package) and
reduced to the triangulated surface that is then analysed like any other mesh:

| Input | Files | Surface analysed |
| --- | --- | --- |
| Tetrahedral mesh | Gmsh `.msh` (ASCII, versions 2 and 4.1), Abaqus `.inp` (`C3D4`, `C3D10`), TetGen `.ele` with its `.node` file, medit `.mesh` | The boundary of the tetrahedra: faces that belong to one tetrahedron only, oriented outwards; interior nodes are dropped |
| Point cloud | `.xyz`, `.pts`: the first three numbers of each line (spaces, tabs, commas or semicolons); header, count and extra columns are skipped | The convex hull of the points, i.e. the boundary of their Delaunay triangulation, as SHAPE's Delaunay option (needs SciPy, `pyshape-particles[analysis]`) |

A file with triangles but no tetrahedra (e.g. a Gmsh or Abaqus surface mesh)
is read as a surface mesh. Ten-node tetrahedra and six-node triangles are read
by their corner nodes. A point cloud's convex hull has no concavities, so its
result carries a warning: for a non-convex particle, reconstruct the surface
with another tool first and analyse the mesh. The same steps are available
for arrays:

<!-- snippet: skip (points and tetrahedra stand for your arrays) -->
```python
from pyshape import analyze_mesh, point_cloud_surface, tetra_boundary

nodes, faces = tetra_boundary(points, tetrahedra)   # tetrahedra: (M, 4) indices
nodes, faces = point_cloud_surface(points)          # points: (N, 3)
result = analyze_mesh(nodes, faces, units="mm")
```

The reader is recorded as `builtin-volume-mesh` or `builtin-point-cloud`. The
browser interface accepts every format above except TetGen's, which needs two
files.
