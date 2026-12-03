# Open meshes and `pyshape-repair`

pySHAPE analyses the surface it is given and never repairs it during the
analysis. When a mesh is open (an edge used by one triangle) or non-manifold
(an edge used by more than two), the volume-based results are unavailable and
the result carries a warning saying whether the openings look like small gaps
left by export or rounding, or like holes:

```python
from pyshape import analyze_file

result = analyze_file("particle.stl")
result.warnings
# ['Open surface: 96 boundary edges. All 96 boundary vertices lie within 0.000144
#   (0.001 x the median edge length) of another boundary vertex: the openings are
#   probably gaps left by export or rounding, which pyshape-repair can close ...']
```

The same text is in the CSV files (`warning` rows), the batch summary and
the browser interface. `diagnose_mesh(nodes, faces)` returns the counts behind it.

Small gaps can be closed by a separate step, which writes a new file that can
be inspected, kept with the data and analysed like any other:

```bash
pyshape-repair particle.stl            # writes particle_repaired.stl and particle_repaired.json
pyshape-repair --check *.stl           # only report; write nothing
pyshape-repair particle.obj --tol 1e-4 -o particle_fixed.stl
```

It merges exactly coincident vertices, removes degenerate and duplicate
triangles, and stitches the boundary: a boundary vertex within the tolerance
(by default `--rel-tol 1e-3` times the median edge length, or an absolute
`--tol` in file units) of another boundary vertex is moved onto it. Only
boundary vertices move, by at most the tolerance; vertices joined by an edge
are never merged, groups do not chain, and stitching is refused if it would
create a non-manifold edge or a duplicate triangle. Holes wider than the
tolerance stay open: holes are not filled, non-manifold edges are not split,
T-junctions are not resolved, and the winding is left to `prepare_mesh`. For
larger repairs, use a dedicated tool such as MeshLab, PyMeshFix or Blender's
3D-Print toolbox, where the result can be checked. The report (also printed)
gives the counts of every step, the tolerance, the largest displacement, the
surface area before and after, the pySHAPE version and the SHA-256 of the
input file. The input is never overwritten, and nothing is written when
nothing changes. Output is STL (binary when lossless, otherwise ASCII with 17
significant digits; `pyshape.write_stl`), or any format trimesh writes, by the
extension of `-o`. In Python:

```python
from pyshape import load_geometry, repair_mesh, write_stl

geometry = load_geometry("particle.stl")
nodes, faces, report = repair_mesh(geometry.nodes, geometry.faces)
print("\n".join(report.summary()))
if report.closed:
    write_stl("particle_repaired.stl", nodes, faces)
```
