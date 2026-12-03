# Analysing particles

Runnable, commented versions of what follows are in [`examples/`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/README.md):
eight short scripts, from one particle to a segmented µCT scan, to read in order.

## Analyze a file

```python
from pyshape import analyze_file

result = analyze_file("particle.stl", units="mm")
print(result.values["surface_area"])  # m²
print(result.values["volume"])        # m³, or None when unavailable

for metric in result.metrics:
    print(metric.key, metric.text)

result.write_csv("particle_SHAPE.csv", keys=["surface_area", "volume"])

import json
json_text = json.dumps(result.to_dict(), allow_nan=False)
```

`analyze_file` loads geometry and delegates to `analyze_mesh(nodes, faces)`.
Both return an `AnalysisResult` containing 35 metric records, always with the
same keys (unavailable values are `None`, with the reason). No window or
server is started. Both take `axes=` (how S, I, L are measured),
`cavities=` (`"fill"` or `"keep"`, see [results.md](results.md)) and
`convex_hull=True` (analyse the convex hull instead of the particle), and `smoothing=N` (N passes of Taubin smoothing before the analysis, for terraced meshes built from voxels; see [scans.md](scans.md#from-ct-to-pyshape-scans-and-labelled-images)), and `decimate=N` (reduce a mesh with more than N faces to about N by quadric edge collapse before the analysis, `simplify_mesh`, then correct it to the volume, centroid and inertia of the full mesh; faster for dense smooth meshes, e.g. laser scans, whose vertices all lie on the convex hull, but not for voxel meshes of convex grains; but the surface area and the descriptors that use it then depend on N, so the result carries a warning). `simplify_mesh(nodes, faces, N, preserve=..., max_error=...)` gives the reduced mesh itself, e.g. for DEM; the Simplify page of the browser interface does the same for files and compares the results (see [Mesh reduction and the Simplify page](simplify.md)). `load_geometry(path)` is also public when you need the
mesh arrays and source metadata.

**Units.** Each metric's `unit` is written for reading: `mm`, `mm²`, `mm³`,
`mm⁵` (principal moments of inertia, per unit density), `µm`; empty for
dimensionless results. The CSV files use the ASCII form, `mm^2`, `mm^3`,
`mm^5`, `um`, also available as `metric.unit_ascii`, so that they open the same
in every spreadsheet program and their column names are plain text. Printing
`metric.unit` can fail on Windows with `UnicodeEncodeError` when Python's
output goes to a file or a pipe instead of a terminal: it is then encoded in
cp1252, which has no `⁵`. Run Python in UTF-8 mode (`python -X utf8 ...`, or
`set PYTHONUTF8=1` beforehand; the default from Python 3.15), or print
`metric.unit_ascii`, which any console accepts:

```python
for metric in result.metrics:
    print(metric.label, metric.text, metric.unit_ascii)  # e.g. "... 0.0123 mm^5"
```

Examples: [01_single_particle.py](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/01_single_particle.py),
[02_units_and_boxes.py](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/02_units_and_boxes.py),
[04_cavities_and_convex_hull.py](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/04_cavities_and_convex_hull.py) and,
for working with `AnalysisResult`, [08_results_in_code.py](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/08_results_in_code.py).

## Batch analysis of a folder

Analyse every particle file in a folder with the same settings. By default each
particle gets its own CSV next to it, with the same name
(`particle_01.stl` → `particle_01.csv`):

```python
from pyshape import analyze_folder

batch = analyze_folder("particles/", units="mm", output_units="mm")
for item in batch.failed:
    print(item.path.name, item.error)  # bad files are reported and skipped
```

The same from the command line (exit code 1 if any file failed):

```bash
pyshape-batch particles/ --units mm --output-units mm
pyshape-batch particles/ --recursive --csv both --suffix _SHAPE --no-overwrite
```

**Several cores.** `workers=N` (`--workers N`) analyses N files at the same time,
in separate processes; the results, their order and the files written are the same
as with one process, and `pyshape_settings.txt` records the number of processes.
`pyshape-batch` uses all the cores but one by default (`--workers 1`: one file after
another); `analyze_folder` uses one process unless `workers` is given. Sixteen
84 000-face meshes with the minimum-volume box took 42.9 s in one process, 11.7 s in
four and 8.2 s in eight (16 logical cores), and no less with more processes. On
Windows and macOS the processes import the calling script again, so a script that
passes `workers` must call `analyze_folder` under `if __name__ == "__main__":`:

```python
from pyshape import analyze_folder

if __name__ == "__main__":
    batch = analyze_folder("particles/", units="mm", axes="min_volume", workers=8)
```

If the processes cannot start or stop, pySHAPE warns and analyses the remaining
files one after another in the calling process.

By default the command writes only the summary, `pyshape_summary.csv` (one row
per particle, the unit in each column header); `--csv particles` writes one CSV
per particle next to its file instead, and `--csv both` both (`--summary`, from
earlier versions, means `both`). Each per-particle CSV is a
`parameter,value,unit` table that also records the input and output units, the
method of the principal dimensions, the treatment of pores and the pySHAPE
version, so that a file read alone says how it was made. Every run also writes
`pyshape_settings.txt` with the settings of the whole run. The CSV files have no
preamble: they are plain tables that spreadsheets and `pandas.read_csv` read as
they are, and the settings are in the separate text file. The principal
dimensions S, I and L are among the default results.

**Form classes.** Each particle's form class on the Zingg diagram (S/I across,
I/L up) — `flat`, `compact`, `bladed` or `elongated` — is written to both CSVs:
the `form_class` row of the per-particle CSV, after a `form_classification` row
naming the scheme, and the `form_class [<scheme>]` column of the summary. By
default the classes are those of Angelidakis et al. (2022): a particle is flat
when their flatness (Eq. 5) is above 0.2, elongated when their elongation is,
bladed when both are, and compact otherwise. `classification="zingg"`
(`--classification zingg`) uses Zingg's (1935) boundaries at S/I = 2/3 and
I/L = 2/3 instead. The two schemes nearly agree on compact particles (the
Angelidakis compact region contains Zingg's, with a thin extra strip near its
corner), but very flat or very elongated particles that Zingg calls bladed are
flat or elongated for Angelidakis et al. `pyshape.form.form_class(S, I, L,
classification)` gives the class of any S, I, L, and `result.form_class` that
of an analysis.

Options: `suffix` (added to each CSV name), `avoid_overwrite` (number new
CSVs instead of overwriting, `--no-overwrite`), `recursive` (include
subfolders), `summary` (write `pyshape_summary.csv` with one row per
particle, with `reader` and `warnings` columns), `write_csv` (one CSV per
particle; `write_csv=False, summary=False`: results only), `keys` (choose the
metrics), `axes` (`--axes`), `cavities`
(`--cavities keep`, see [results.md](results.md)), `convex_hull` (`--convex-hull`),
`classification` (`--classification angelidakis|zingg`, the form classes above)
and `strict_stl` (`--strict-stl`, see
[Reading STL files](formats.md#reading-stl-files)). Warnings are in
`item.result.warnings` and printed by the command.
Every format `analyze_file` reads is included. Inputs with the same name
(`a.stl` and `a.obj`) never overwrite each other's CSV.
Example: [03_batch_folder.py](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/03_batch_folder.py).

## Analyze arrays or call individual functions

```python
import numpy as np
from pyshape import analyze_mesh, surface_area, surface_orientation_tensor

nodes = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=int)

print(surface_area(nodes, faces))
C, F, E, eigenvalues, eigenvectors = surface_orientation_tensor(nodes, faces)
result = analyze_mesh(nodes, faces)
# This is an open surface: area is available; volume-dependent results are not.
print(result.values["surface_area"])
```

All existing low-level public imports remain available, including tetrahedral
volume/inertia and roughness functions. The high-level triangle-mesh analysis
does not derive surface roughness or tetrahedral inertia automatically.

## Get the surface that is analysed

Before computing any descriptor, `analyze_file` and `analyze_mesh` prepare the
mesh (module `pyshape.preprocess`): every closed shell is oriented consistently
and outwards, and several shells are merged into one solid or, with
`cavities="keep"`, nested shells become cavities (see [results.md](results.md)).
`prepare_mesh` returns that surface; call it directly to inspect or save it:

```python
import numpy as np
from pyshape import load_geometry, prepare_mesh

geometry = load_geometry("particle.stl")
nodes, faces = prepare_mesh(geometry.nodes, geometry.faces)  # inputs are not modified
np.savez("particle_prepared.npz", nodes=nodes, faces=faces)
```

An open mesh is returned unchanged; a closed surface that cannot be oriented
(e.g. a Klein bottle) raises `ValueError`. Its docstring (`help(prepare_mesh)`)
lists the steps and the cases accepted without a warning.
`prepare_solid(nodes, faces, cavities="keep")` returns a `PreparedSolid` with
the material surface, the outer envelope, the cavity-wall flags and the number
of cavities.
