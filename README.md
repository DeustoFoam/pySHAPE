![pySHAPE: SHape Analyser for Particle Engineering](pyshape/static/pyshape-logo.svg)

# pySHAPE: SHape Analyser for Particle Engineering

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24004678.svg)](https://doi.org/10.5281/zenodo.24004678)

[Features](#features) · [Project layout](#project-layout) · [Installation](#requirements-and-installation) · [Run the browser interface](#run-the-browser-interface) · [Quick start](#quick-start) · [Input and results](#input-and-result-contract) · [HTTP API & Web GUI](#optional-http-api-and-html-gui) · [Examples](#examples) · [Tests](#tests) · [Publishing](#building-and-publishing) · [Citation](#citation-and-acknowledgement) · [Licence](#licence) · [Branding](#logo-and-branding)

pySHAPE extends SHAPE, the SHape Analyser for Particle Engineering by Vasileios Angelidakis, Sadegh Nadimi and Stefano Utili ([Computer Physics Communications 2021](https://doi.org/10.1016/j.cpc.2021.107983)), to Python. It is built on SHAPE and adds further descriptors and input formats, µCT scans, a browser interface and a Python library. See the [SHAPE repository](https://github.com/vsangelidakis/SHAPE) for the MATLAB toolbox and its history.

The Python package provides tools for 3D particle geometry and form analysis. It does not yet include every feature of the MATLAB toolbox.

## Features

- Geometry: surface area, enclosed volume, centroid and principal moments of inertia of closed
  triangle meshes (and of tetrahedral meshes)
- Inputs, as in the original SHAPE: triangle meshes (STL, OBJ, PLY, OFF, GLB,
  3MF, DAE), tetrahedral meshes (Gmsh, Abaqus, TetGen, medit), point clouds
  (`.xyz`, `.pts`) and segmented or greyscale 3D images
- Principal dimensions S, I, L from a PCA-aligned box (fast), an oriented
  bounding box of minimum volume, surface area or edge sum
  (orientation-independent) or the axis-aligned box, as in the original SHAPE,
  or from an equivalent ellipsoid: inertia-equivalent, or least-squares fitted
  to the surface
- Diameter of the minimal bounding sphere, and analysis of the convex hull
  instead of the particle (`convex_hull=True`), as SHAPE's convex-hull particle
- Surface-based form (independent of any box): Wadell sphericity, convexity, and
  the surface orientation tensor (compactness C, flakiness F, elongation E)
- Form from S, I, L: Krumbein sphericity, Zingg ratios, and Potticary, Kong-Fonseca and Angelidakis et al. (2022) flatness/elongation parameters
- Multi-component particles (e.g. clumps of spheres) as a solid union, and
  internal cavities (`cavities="keep"`): nested closed shells by the even-odd
  rule, with cavity count, cavity volume and porosity
- Surface roughness statistics
- STL loading with a built-in ASCII/binary parser (no extra package), trimesh
  as a recorded fallback, and other formats through trimesh
- An installable, headless Python library with JSON-compatible analysis results
- Batch analysis of a folder (`analyze_folder`, `pyshape-batch`)
- Grains of µCT scans and labelled 3D images (`voxel` extra): grey-level
  classes (several densities, classes to ignore), noise rule, watershed
  separation, meshing and analysis of every grain (`pyshape-voxel`, the Scan page
  of the browser interface)
- Diagnosis of open meshes (gaps left by export or rounding, or holes) and a
  separate, conservative repair command (`pyshape-repair`) that writes a
  repaired copy of the file with a report; the analysis never changes the input
- Optional local HTTP API and browser interface, running on your computer; the
  preview colours the outer and inner side of the surface and the cavity walls
  differently and has an opacity control (default 20 %)
- In-app help: a short description on hover and, on click, the definition,
  formula and references of each result and control

## Project layout

- `pyshape/` — Python package
- `pyshape/io.py` — file loading (built-in STL parser; other formats through trimesh)
- `pyshape/preprocess.py` — mesh preparation: validation, orientation of closed
  shells, solid union and cavities (`prepare_mesh`, `prepare_solid`)
- `pyshape/analysis.py` — shared analysis service (descriptors and results),
  independent of the interfaces
- `pyshape/geometry.py`, `pyshape/form.py`, `pyshape/roughness.py` — the
  low-level geometry, form and roughness functions
- `pyshape/bounding.py` and `pyshape/ellipsoid.py` — principal dimensions from
  an oriented bounding box or an equivalent ellipsoid
- `pyshape/batch.py` — batch analysis of a folder (`pyshape-batch`)
- `pyshape/repair.py` — diagnosis of open meshes and the repair command
  (`diagnose_mesh`, `repair_mesh`, `pyshape-repair`)
- `pyshape/descriptors.py` — help texts of the results and controls, used by the browser interface
- `pyshape/web.py` and `pyshape/static/` — optional API and browser viewer
- `examples/` — runnable demos and bundled STL assets;
  `examples/assets/synthetic/` is a fixed collection of synthetic test particles
  (sphere, ellipsoid, cuboid, torus, rough particle, overlapping spheres, open
  surfaces, and solids with cavities), made by `examples/make_synthetic_assets.py`
- `tests/` — unit tests
- `tools/audit.py` and `tools/baseline/` — audit of functions and results
  against a recorded baseline ([docs/audit.md](docs/audit.md))
- `validation/` — verification against exact solutions and the original SHAPE
- `pyproject.toml` — package metadata and optional dependency groups
- `requirements.txt` — convenience installation of all development/viewer extras

## Requirements and installation

Python 3.12 or later is required (tested on 3.12, 3.14 and 3.15). The core
library depends only on NumPy and does not import FastAPI or SciPy at startup. On Python 3.15 the solid-union backend (`manifold3d`) has no
binary wheel yet, so multi-component particles need Python 3.12 to 3.14 for now.

Install into a virtual environment. On Debian, Ubuntu and derivatives (and on
other systems with a system-managed Python), `pip install` outside one fails
with `error: externally-managed-environment` (PEP 668). Create the environment
once, and activate it in every new terminal before using pySHAPE:

```bash
python3 -m venv .venv          # may need: sudo apt install python3-full
. .venv/bin/activate           # Windows: .venv\Scripts\activate
```

From a local checkout (with the environment active):

```bash
python -m pip install .
# Editable installation while developing:
python -m pip install -e ".[mesh,analysis,web,dev]"
```

From another project, directly from GitHub:

```bash
python -m pip install "pyshape @ git+https://github.com/DeustoFoam/pySHAPE.git"
# Include all file loaders, convexity and the minimum-volume bounding box:
python -m pip install "pyshape[mesh,analysis] @ git+https://github.com/DeustoFoam/pySHAPE.git"
```

Pin a release tag or commit instead of a moving branch for reproducible
downstream installations. The Python import name is `pyshape`.

Optional extras can be combined:

| Extra | Purpose |
| --- | --- |
| `mesh` | Trimesh loaders and Manifold solid unions for multi-sphere/multi-component particles; some file formats need additional trimesh dependencies |
| `analysis` | SciPy convex-hull volume and convexity |
| `web` | FastAPI, Uvicorn, multipart uploads, the bundled HTML viewer, and the multi-component union backend |
| `voxel` | scikit-image, tifffile and SciPy for µCT scans and labelled 3D images (`pyshape-voxel`, the Scan page) |
| `dev` | Pytest, HTTP test client, and build tooling |

To install all development and viewer dependencies:

```bash
python -m pip install -r requirements.txt
```

### Run the browser interface

Install once (from the repository folder), then start the interface:

```bash
python -m pip install ".[web,mesh,analysis]"

python -m pyshape.web    # opens http://127.0.0.1:8000 in your browser
```

The interface opens in your browser once the server is ready, and the window
that started it says where it runs: keep that window open while you use the
interface, and press Ctrl+C there to stop it. If port 8000 is in use, the first
free port after it is used and named in that message.

This command works from any folder. Do not run the file directly
(`python pyshape/web.py`): it is part of the package and fails with
`attempted relative import with no known parent package`.

The install also creates the shortcuts `pyshape-web` and
`pyshape-batch` (see [Batch analysis](#batch-analysis-of-a-folder)). If pip
warns that its `Scripts` folder "is not on PATH", either add that folder to
PATH or keep using the `python -m` commands above. If a package of the `web`
extra is missing, the command names it and gives the line that installs it
into the Python that ran it.

**Without installing Python (Windows).** Each [release](https://github.com/DeustoFoam/pySHAPE/releases)
has a portable zip, `pySHAPE-<version>-windows-python<version>.zip` (about
90 MB; 240 MB unpacked): the official embeddable Python for Windows with
pySHAPE and its `web`, `analysis`, `mesh` and `voxel` extras. Unzip it anywhere
(Desktop, USB stick) and double-click `start.bat`: no installation,
administrator rights, pip or internet are needed. It still runs `python.exe`,
so computers whose software policy blocks it block the zip too. The zip is
built, and tested by starting it and analysing a particle, by the workflow
`.github/workflows/portable.yml` (`python tools/portable/build.py` builds it on
any Windows computer).

## Quick start

Runnable, commented versions of what follows are in [`examples/`](examples/README.md):
eight short scripts, from one particle to a segmented µCT scan, to read in order.

### Analyze a file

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
`cavities=` (`"fill"` or `"keep"`, see the contract below) and
`convex_hull=True` (analyse the convex hull instead of the particle). `load_geometry(path)` is also public when you need the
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

Examples: [01_single_particle.py](examples/01_single_particle.py),
[02_units_and_boxes.py](examples/02_units_and_boxes.py),
[04_cavities_and_convex_hull.py](examples/04_cavities_and_convex_hull.py) and,
for working with `AnalysisResult`, [08_results_in_code.py](examples/08_results_in_code.py).

### Batch analysis of a folder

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
(`--cavities keep`, see the contract below), `convex_hull` (`--convex-hull`),
`classification` (`--classification angelidakis|zingg`, the form classes above)
and `strict_stl` (`--strict-stl`, see
[Reading STL files](#reading-stl-files)). Warnings are in
`item.result.warnings` and printed by the command.
Every format `analyze_file` reads is included. Inputs with the same name
(`a.stl` and `a.obj`) never overwrite each other's CSV.
Example: [03_batch_folder.py](examples/03_batch_folder.py).

### Analyze arrays or call individual functions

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

### Get the surface that is analysed

Before computing any descriptor, `analyze_file` and `analyze_mesh` prepare the
mesh (module `pyshape.preprocess`): every closed shell is oriented consistently
and outwards, and several shells are merged into one solid or, with
`cavities="keep"`, nested shells become cavities (see the contract below).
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

### Reading STL files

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

### Tetrahedral meshes and point clouds

As in the original SHAPE, a particle can also be given as a tetrahedral mesh
or as a point cloud. Both are read by built-in readers (no extra package) and
reduced to the triangulated surface that is then analysed like any other mesh:

| Input | Files | Surface analysed |
| --- | --- | --- |
| Tetrahedral mesh | Gmsh `.msh` (ASCII, versions 2 and 4.1), Abaqus `.inp` (`C3D4`, `C3D10`), TetGen `.ele` with its `.node` file, medit `.mesh` | The boundary of the tetrahedra: faces that belong to one tetrahedron only, oriented outwards; interior nodes are dropped |
| Point cloud | `.xyz`, `.pts`: the first three numbers of each line (spaces, tabs, commas or semicolons); header, count and extra columns are skipped | The convex hull of the points, i.e. the boundary of their Delaunay triangulation, as SHAPE's Delaunay option (needs SciPy, `pyshape[analysis]`) |

A file with triangles but no tetrahedra (e.g. a Gmsh or Abaqus surface mesh)
is read as a surface mesh. Ten-node tetrahedra and six-node triangles are read
by their corner nodes. A point cloud's convex hull has no concavities, so its
result carries a warning: for a non-convex particle, reconstruct the surface
with another tool first and analyse the mesh. The same steps are available
for arrays:

```python
from pyshape import analyze_mesh, point_cloud_surface, tetra_boundary

nodes, faces = tetra_boundary(points, tetrahedra)   # tetrahedra: (M, 4) indices
nodes, faces = point_cloud_surface(points)          # points: (N, 3)
result = analyze_mesh(nodes, faces, units="mm")
```

The reader is recorded as `builtin-volume-mesh` or `builtin-point-cloud`. The
browser interface accepts every format above except TetGen's, which needs two
files.

### Open meshes and `pyshape-repair`

pySHAPE analyses the surface it is given and never repairs it during the
analysis. When a mesh is open (an edge used by one triangle) or non-manifold
(an edge used by more than two), the volume-based results are unavailable and
the result carries a warning saying whether the openings look like small gaps
left by export or rounding, or like holes:

```python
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

### From CT to pySHAPE: scans and labelled images

pySHAPE analyses the grains of a 3D image, either a **greyscale µCT scan**,
which it segments with a deliberately simple method, or a **labelled image**
(one integer per grain, 0 for the background) made by a segmentation program.
Each grain is cropped, meshed by marching cubes of its voxels, scaled by the
voxel size and analysed like any particle, in memory; STL files are written
only on request. Install the `voxel` extra (scikit-image, tifffile).

Formats: a folder of TIFF slices (in the natural order of the file names), a
multi-page TIFF file, or a `.npy` file. Only the slices of the chosen region
are read, so large scans can be processed in parts.

**Voxel size.** Always given explicitly: one value for cubic voxels, or
`(dx, dy, dz)`, i.e. the XY pixel size and the Z spacing between slices, in the
input units. It is never taken from the files, because scanners and
reconstruction programs can disagree; what the files say is reported as a note.

**Segmentation of a greyscale scan** (`pyshape.segment_volume`):

1. A light Gaussian filter (`smooth_sigma`, default 1 voxel in the command and
   the browser) reduces noise.
2. Voxels at or above the lowest bound of the **particle classes** are solid.
   Noise is then judged by connectivity: connected specks of solid and enclosed
   holes smaller than `min_region` voxels are removed or filled.
3. Touching grains are separated by a watershed of the distance map, started
   from its h-maxima (`split="watershed"`, depth `h` in voxels: larger values
   split less), or kept together (`split="none"`).
4. Each grain belongs to the class that contains the **median grey value of its
   interior**. Several particle classes can be defined for a mix of densities; a
   small dense inclusion does not change a grain's class, and grains of an
   **ignore** class (e.g. a mineral to leave out) are dropped. An ignore range
   below the particle threshold (e.g. a container wall darker than the grains)
   flags the grains that touch it.
5. Each grain's surface is set half-way between the background and its own
   grey level, so that dense grains are not enlarged by the low threshold of
   lighter ones (`refine_levels`).

For difficult scans (low contrast, strong noise, grains with large contacts,
touching grains of different density), segment with a dedicated program such as
spam, 3D Slicer or Fiji with MorphoLibJ and give pySHAPE the labelled image.

```python
from pyshape import GreyClass, VolumeSource, analyze_labels, segment_volume

source = VolumeSource("scan_slices/")             # nothing is read yet
volume = source.read((slice(400, 600), slice(450, 850), slice(450, 850)))  # z, y, x
seg = segment_volume(volume, [GreyClass("sand", 24000, 34000),
                              GreyClass("dense", 34001, float("inf"))],
                     voxel_size=6.201, smooth_sigma=1, min_region=64,
                     split="watershed", h=4, min_voxels=200)
grains = analyze_labels(seg, 6.201, units="um", output_units="um", exclude_border=True)
for grain in grains:
    if grain.ok:
        print(grain.label, grain.result.source_details["class"],
              grain.result.values["sphericity_wadell"])
```

A labelled image is read with `load_labels(path, voxel_size=..., crop=...)`
(a greyscale scan given by mistake is rejected) and analysed the same way.

The same from the command line (in `<input>_pyshape/`: the summary,
`pyshape_settings.txt` and, with `--csv particles` or `both`, one CSV per grain):

```bash
# a labelled image
pyshape-voxel labels.tif --voxel-size 6.201 --units um --output-units um --summary
# a greyscale scan, with two particle classes and a region
pyshape-voxel scan_slices/ --voxel-size 6.201 --units um --crop 400:600,450:850,450:850 \
    --class sand:24000:34000 --class dense:34001:max --h 4 --min-voxels 200 \
    --exclude-border --summary --export-stl --save-labels
```

In the browser, the **Scan (µCT)** page of `pyshape-web` does the same
interactively: choose the folder of slices (sent one by one to the local server
and deleted when the page is closed), browse Z, Y and X sections, read the grey
value under the pointer, set the classes on the histogram, choose the region,
segment, check the grain outlines on the sections, and analyse. The histogram
of grey values covers the whole range of the scan (one bin per grey value for an
8-bit scan); 8- and 16-bit, signed 16-bit and 32-bit float scans are read as
they are. Next to the table of grains, the **Histograms** and **Zingg** tabs
chart the results as on the Batch page, by grain class. The CSV of
each grain, the summary and, if asked, each grain's mesh (STL) are written to a
working folder, by default `pySHAPE` inside the scan folder (Edge and Chrome can
write to a folder; other browsers download them as a zip). **Export the grain
meshes (STL)** writes the meshes right after the segmentation, without analysing
them. Both write `pyshape_settings.txt`, which records the scan, region, voxel
size, classes and segmentation settings.

**Whole scans and memory.** The segmentation needs about 30 bytes per voxel at
its peak with the watershed (25 without), far more than the scan itself, so a
region that does not fit in the memory budget (by default half of the free
memory; `--memory GB`, or *Memory limit* on the Scan page) is segmented in
**blocks**. Each block is processed with an overlapping margin sized from the
grains (measured first on a sample block), and each grain is written whole by
the block that holds its centroid; a grain that still reaches the edge of the
margin is segmented again on its own, in a box around it, rather than the whole
block. The labels are kept in a file on disk
(5 bytes per voxel), not in memory, and a labelled image is copied there a few
slices at a time. The whole 1095 × 1316 × 1316 sand scan of the dataset below
(1.9 billion voxels) was segmented in 32 blocks with a budget of 6.6 GB: 42
minutes on one core, a peak of 7.2 GB of private memory instead of about 74 GB
in one pass, 2 675 grains, none written twice or cut by a block boundary.
**Several processes.** Blocks can be segmented in several processes at once
(`--segment-workers N`, `workers=N`, *Processes* on the Scan page; default 1).
The split into blocks stays automatic; what you choose is the number of
processes and the memory. Each process holds its own block, so the memory
budget is shared between them and the blocks are smaller: more of the work goes
into their margins, and the processes also share the memory bandwidth. More
processes pay off when each still gets a large block, so raise the memory with
them. On the whole sand scan below (1.9 billion voxels, grains 60–100 voxels
across), a 42 GB budget took 10.9 minutes in one process (2 blocks) and 5.1
minutes in 4 (8 blocks, 49 % extra work in the margins), with the same 10 929
grains; on a 512³ region, 27 blocks took 231 s in one process and 68 s in
eight. With the same 42 GB, 8 processes would cut the whole scan into 30 blocks
with 126 % extra work in the margins. The plan (processes, blocks, extra work in the
margins) is printed and shown with the progress of the Scan page, with a warning
when the blocks are mostly margin, and is recorded in the settings. The labels
are the same as in one process with the same blocks.
The grains are then meshed and analysed in parallel processes (all the cores
but one; `--workers`, `workers=`), with the same results as in one process.
The Scan page keeps its temporary files (uploaded slices, labels) in
`.pyshape-temp` in the folder where `pyshape-web` was started, or in the folder
given with `pyshape-web --work-dir`, not in the system's temporary folder. On a 300 × 600 × 600 region of a sand scan, blocks and a single pass
gave the same 505 grains; 498 were identical voxel for voxel, and the others
differed where two watershed markers of equal height met inside a grain, a
tie that a single pass also settles arbitrarily. The blocks used are recorded
in the settings. The Scan page shows the progress block by block, with the
time left, and can stop after the current block.

A small synthetic scan with known grains and its exact labels are in
`examples/assets/synthetic_scan/` (see its README). The workflow was tested on
the dry natural sand scan of the open dataset of Nadimi et al. (2024),
*Micro computed tomography images of capillary actions in rough and irregular
granular materials*, Scientific Data 11, 78,
<https://doi.org/10.1038/s41597-024-02925-w> (48 tomograms of glass beads
and sands at 6.2 µm voxels).

Each grain's result records its `label`, `class`, voxel size, meshing, voxel
count, `voxels_across` (diameter of the sphere of equal voxel volume),
`touches_border`, `n_parts` and, with ignore classes, `touches_ignored`
(`AnalysisResult.source_details`, CSV rows and summary columns), with warnings
for grains cut by the border, next to ignored voxels, or smaller than the size
from which the validation study found reliable volumes and dimensions (below).

**Resolution and meshing.** A mesh of voxels is terraced: its surface area is
too large whatever the resolution, which lowers the Wadell sphericity and
distorts the surface orientation tensor. Volume, inertia and the principal
dimensions converge. By default (`meshing="mask"`) the grain is meshed as
labelled; three options reduce the terracing:

| Option | What it does |
| --- | --- |
| `meshing="grey"` (`--meshing grey`, Scan page) | Meshes the scan's grey values at each grain's surface level, within one voxel of the label; at contacts with other grains the surface follows the labels. Needs a scan segmented by pySHAPE (or `scan=` and `grey_settings=`). |
| `meshing="blur"` (`--meshing blur`) | Blurs the label mask by a Gaussian of `blur_sigma` (0.7) voxels before meshing it. |
| `smoothing=N` (`--smoothing N`) | N passes of Taubin smoothing of the mesh before the analysis; also for any mesh (`analyze_file`, `pyshape-batch`). Exported STL files are not smoothed. |

The validation study (`validation/voxel_study.py`, issue #43) voxelised a
sphere, a 3:2:1 ellipsoid, a 4:2:1 cuboid and an irregular particle at 10 to
100 voxels across (equivalent diameter), at random orientations and
sub-voxel offsets, and compared each meshing with the original mesh
(`validation/results/`). Errors in the worst of 4 particles × 5 repeats,
at 30 and 100 voxels across (volume and area relative; Wadell sphericity and
C absolute):

| Meshing | Volume | Surface area | Wadell sphericity | C | Reliable from |
| --- | --- | --- | --- | --- | --- |
| mask (default) | 0.5 % / 0.0 % | +9 % / +9 % | −0.08 / −0.08 | 0.22 / 0.16 | 50 voxels |
| mask, 20 Taubin passes | 0.3 % / 0.0 % | 2.7 % / 0.8 % | 0.02 / 0.005 | 0.03 / 0.05 | 30 voxels |
| blur (σ = 0.7) | 1.3 % / 0.1 % | 3.9 % / 1.3 % | 0.02 / 0.01 | 0.04 / 0.06 | 30 voxels |
| grey (ideal scan) | 0.6 % / 0.1 % | 2.9 % / 0.6 % | 0.02 / 0.004 | 0.015 / 0.009 | 20 voxels |

"Reliable from" is the size from which the volume was within 2 % and S, I, L
(PCA and minimum-volume boxes) within 5 % for every case; flat particles set
it, as their short side is a fraction of the equivalent diameter. A grain
smaller than that gets a warning (`MIN_VOXELS_ACROSS_BY_MESHING`). The form
class was right in every case. The grey meshing here used an ideal scan (the
fraction of each voxel inside the particle); in a real scan, blur and noise
add their own error, and the Gaussian filter of the segmentation moves the
surface of a convex grain inwards by about σ²/R voxels.

Examples: [05_labelled_image.py](examples/05_labelled_image.py) (labelled image),
[06_segment_a_scan.py](examples/06_segment_a_scan.py) (greyscale scan) and
[07_whole_scan_in_blocks.py](examples/07_whole_scan_in_blocks.py) (blocks, labels
on disk, parallel analysis), all on the synthetic scan.

### Input and result contract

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
- `axes="inertia_ellipsoid"` and `axes="fitted_ellipsoid"` take S, I, L as
  the full axes 2c ≤ 2b ≤ 2a of an equivalent ellipsoid (`pyshape.ellipsoid`;
  NumPy only):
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
    weighting="none")` reproduces SHAPE's unweighted fit.

  Ellipsoid axes are not enclosing dimensions: they differ from box dimensions
  by a factor that depends on the shape (the inertia-equivalent ellipsoid of a
  cuboid has axes √(5/3) ≈ 1.29 times its sides), and a thin tip or corner adds
  reach but little material, so the form indices and Zingg classes from them are not directly
  comparable with box-based ones. The equivalent ellipsoid generally does not
  have the particle's volume.
- None of the methods assumes that the particle is at the coordinate
  origin. The boxes are centred on the midpoint of the vertex extents along
  their directions, the inertia-equivalent ellipsoid on the barycentre (volume
  centroid), and the fitted ellipsoid on the centre of the fitted quadric,
  which is fitted along with the axes and need not be the barycentre.
  `pca_box`, `min_volume_box`, `min_surface_area_box`, `min_sum_edges_box`,
  `aabb_box`, `inertia_ellipsoid` and `fitted_ellipsoid` return the centre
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

### Optional HTTP API and HTML GUI

```bash
python -m pip install ".[web,analysis]"
pyshape-web
# Equivalent:
python -m pyshape.web
```

The server listens on 127.0.0.1 (this computer only) and opens
<http://127.0.0.1:8000> in the browser when it is ready; the start-up message
gives the address, how to stop the server, and the command that starts it again
(`python -m pyshape.web` when `pyshape-web` is not on PATH). Options:

- `--port N`: listen on port N. Without it, port 8000 is used, or the first free
  port after it when 8000 is taken (the message says which); a port given with
  `--port` that is in use stops the start with a message instead.
- `--no-browser`: do not open the browser (e.g. on a server, or when calling the
  HTTP API from another program). Without a graphical session on Linux the
  browser is not opened either.
- `--host`: the address to listen on (default `127.0.0.1`).
- `--work-dir`: the folder of the Scan page's temporary files (see above).

The pages share one layout: the settings on the
left, then (beside them) the preview, if any, and a **Results** section with
the download button in its heading and the results in tabs (Table first). The
**Scan (µCT)** page is described [above](#from-ct-to-pyshape-scans-and-labelled-images). The other two
pages:

- **Single particle** (`/`): upload a mesh file, choose input and output
  units, the principal-dimensions method, the treatment of nested shells and
  the form classes, view grouped results with the particle's form class,
  select descriptors, and download CSV. The **Zingg** tab places the particle
  on the Zingg diagram with the classes of both schemes (Angelidakis et al.
  2022 tinted, Zingg 1935 dashed) and can be saved as a PNG image. The interactive
  mesh preview supports grab-and-turn dragging (the surface under the pointer
  follows it), zoom, an XYZ triad, auto-rotation and an opacity control
  (5–100 %, default 20 %). Each triangle is coloured by the side facing the
  viewer: light blue outside, darker blue inside; cavity walls are orange.
  The axes are depth-sorted with the triangles, so the translucent surface
  veils the parts inside or behind the particle.
  For large meshes only the preview is sampled (at most 5000 triangles);
  analysis always uses the full mesh.
- **Batch** (`/batch`): choose a folder (optionally with subfolders) or several
  mesh files and analyse them all with the same settings. A table shows the
  status of each file. Failed files are reported and skipped. Download each
  CSV from the table, or a zip with the chosen CSV files (summary only by
  default; one CSV per particle named after its mesh file, files with the same
  name in different formats getting `_1`, `_2`, ...; or both) and
  `pyshape_settings.txt`. To write the files straight into the folder, use
  `pyshape-batch` instead. Once the files are analysed, the **Histograms** tab
  shows the distribution of any result (equivalent diameter by default; also
  volume, Wadell and Krumbein sphericity, convexity, S, I, L, flatness,
  elongation, ...) with its mean, SD and range, and its cumulative curve with
  D10, D50 and D90, by number or by volume (for the equivalent diameter, a
  particle size distribution as from a sieve analysis). Each particle counts at
  the middle of its own step of the curve, so D50 by number is the median. The
  **Zingg** tab shows the Zingg diagram (S/I across, I/L up, as in Fig. 6 of
  Angelidakis et al., 2022) with the form classes
  Flat, Compact, Bladed and Elongated of the chosen scheme and their counts.
  Every chart can be saved as a PNG image; the Table tab keeps the list of
  files.

**In-app help.** On both pages, hovering over a control or a result shows a
one-line description. The **?** next to a control, or a click on a result's
name, opens its definition, formula, what it depends on (e.g. the bounding box)
and its references. The texts live in `pyshape.descriptors`, keyed by metric
key and control name, and are served as JSON by `GET /api/descriptors`.

![pySHAPE browser interface showing a generated multi-sphere particle, its solid-union preview, and grouped analysis results](docs/images/web-viewer.png)

*Browser viewer analysing a generated three-sphere demonstration mesh as one
solid particle. The logo, mesh, and screenshot shown here were created for pySHAPE.*

Both pages and the HTTP API accept the formats of the library except the text
glTF (`.gltf`), up to 32 MiB per file: STL, the native format, read by
pySHAPE's built-in parser (see [Reading STL files](#reading-stl-files)), and OBJ, PLY, OFF, GLB, 3MF and DAE, read by trimesh (any case
of the extension). The
reader is chosen by the extension, and every mesh is then
prepared in the same way (orientation of closed shells, solid union or, with
`cavities=keep`, cavities). Each
upload must be one **self-contained file**: `.gltf` is not accepted because it
usually keeps its buffers in separate files (export `.glb`), a `.glb` that
refers to external buffers or images is rejected, and OBJ or DAE
references to materials and textures are not available. Formats other than STL
need trimesh (`pyshape[mesh]`, included in `pyshape[web]`); without it the
server answers 503. DAE files also need `pycollada` (`pip install pycollada`),
which no pySHAPE extra installs. Uploads use temporary files that are removed after each request; no server-side
analysis sessions are retained. CSV export resubmits and analyses the file.
Browser downloads follow the browser's save/duplicate-filename behaviour rather
than writing alongside a file on the server.

Call it from another application (here on port 8000):

```bash
curl -F "file=@particle.stl" -F "units=mm" \
  http://127.0.0.1:8000/api/analyze

curl -F "file=@particle.stl" -F "units=mm" \
  -F "keys=surface_area,volume" \
  http://127.0.0.1:8000/api/export -o particle_SHAPE.csv
```

- `POST /api/analyze`: multipart `file`, optional `units` (default `as-is`),
  `output_units` (default `m`), `axes` (default `pca`), `cavities` (default
  `fill`), `include_preview` (default `false`) and `include_csv`
  (default `false`) with optional `keys`. Returns the same JSON data
  as the Python result, plus `preview` (with `cavity_triangles` for the
  cavity walls) and `csv` (the text `/api/export` returns) when requested.
  `reader`, `reader_version` and `warnings` tell which reader loaded the file
  and why a fallback was used.
- `POST /api/export`: multipart `file`, optional `units`, `output_units`,
  `axes`, `cavities` and comma-separated `keys`. Returns CSV.
- `GET /api/health`: readiness response.
- `/docs`: generated interactive API documentation.
- Invalid data/selection (including an unknown `cavities` value) returns 422, unsupported extensions (including
  `.gltf`, and `.glb` files with external buffers or images) 415, and uploads exceeding the
  file-size limit 413. A missing dependency (trimesh for non-STL formats, or
  the union backend) returns 503.

For ASGI integration use `from pyshape.web import create_app`. The server
binds to loopback by default and is intended for local use. It has no
authentication, deployment-level request-body limits, or resource isolation.
Do not expose it directly to untrusted users; remote deployment needs
appropriate authentication, proxy limits, and workload isolation.
STL uploads are read by pySHAPE's own parser (trimesh only as the fallback
described above); uploads in the other formats are parsed by trimesh. Some of these formats can refer to other files,
so pySHAPE requires trimesh 5.0 or later, which refuses references outside the
upload's temporary folder (that folder holds only the uploaded file), and
rejects `.gltf` uploads and `.glb` files that refer to external buffers or images before
trimesh reads them. The server still binds to the local host by default, and
the 32 MiB limit is unchanged.

## Examples

[`examples/README.md`](examples/README.md) lists eight short scripts that each
show one complete task with the library, to read in order, with the extras
each needs. They run on the data in `examples/assets/` and are run by the
tests (`tests/test_examples.py`):

```bash
python examples/01_single_particle.py           # one particle, results, CSV
python examples/02_units_and_boxes.py           # units; S, I, L by every method
python examples/03_batch_folder.py              # a folder and its summary table
python examples/04_cavities_and_convex_hull.py  # cavities, porosity, convex hull
python examples/05_labelled_image.py            # grains of a labelled image
python examples/06_segment_a_scan.py            # segment a greyscale µCT scan
python examples/07_whole_scan_in_blocks.py      # scans larger than the memory
python examples/08_results_in_code.py           # results in code; D10/D50/D90
```

Single low-level functions:

```bash
python examples/stl_area_and_orientation.py
python examples/tetra_volume_inertia.py
python examples/form_metrics_demo.py
python examples/shapes_gallery.py
```

`examples/assets/synthetic/` holds 14 synthetic particles (binary STL,
dimensionless coordinates) for tests and for trying the interfaces: sphere,
ellipsoid, cuboid, subdivided cube, regular tetrahedron, torus, rough
particle, two overlapping spheres, two open surfaces (one with a hole, one
with small gaps along a seam), and four solids with cavities. `python examples/make_synthetic_assets.py` regenerates them; their
[README](examples/assets/synthetic/README.md) says what each is for.

## Tests

Install test and optional analysis/API dependencies, then run:

```bash
python -m pip install -e ".[mesh,analysis,web,dev]"
python -m pytest -q tests
```

Tests cover the public Python API, existing helpers, STL reading and its fallback,
mesh preparation and solid unions, cavities (on the synthetic particles in
`examples/assets/synthetic/`), the principal-dimension methods, unit
conversion, explicit unavailable metrics, the form classes, the help texts,
the preview colours, HTTP responses, CSV output, batch analysis, bundled web
assets, the audit baseline and the numbered examples (each run as a script).
`tests/test_charts_js.py` runs the chart code (D10/D50/D90 on known
distributions, form classes) in headless Chrome, Chromium or Edge. Tests that
need an optional extra (SciPy, manifold3d, FastAPI, scikit-image) or a browser
are skipped without it. CI runs the suite and builds the distribution, then
checks that the installed wheel imports and analyses without UI dependencies.

### Checking that existing behaviour is preserved

The audit tool compares the code with a recorded baseline: public functions
and their signatures, CLI options, HTTP routes, and the results of a fixed set
of reference meshes. It also lists every function with its location and
whether it is exported, documented, tested or deprecated. See
[docs/audit.md](docs/audit.md).

```bash
python tools/audit.py tests   # unit tests + comparison with the baseline
python tools/audit.py list    # inventory of functions, classes and methods
```

## Building and publishing

The package version is defined once, in `pyshape/__init__.py` (`__version__`). To build wheel and source archives:

```bash
python -m pip install ".[dev]"
python -m build
```

The resulting archives are in `dist/`; the HTML/JS/CSS assets and GPL licence
are included. Install a wheel in a fresh environment to validate a release.
Before publishing to PyPI, confirm ownership/availability of the distribution
name `pyshape` (change `project.name` if needed), update the version in
`pyproject.toml` and the API metadata, run tests, and create a release tag.
An import name and a distribution name can differ.

For a registry release, install Twine, run `python -m twine check dist/*`,
then upload to TestPyPI or PyPI using credentials configured outside this
repository. No branch push or registry publication is performed automatically.
Anyone distributing pySHAPE must preserve its GPL licensing and its attribution to SHAPE.

## Citation and acknowledgement

If you use pySHAPE, please cite the software release you used (see
[CITATION.cff](CITATION.cff); a Zenodo DOI is minted for every GitHub release)
and the SHAPE paper, which pySHAPE extends:

Angelidakis, V., Nadimi, S. and Utili, S., 2021. [SHape Analyser for Particle Engineering (SHAPE): Seamless characterisation and simplification of particle morphology from imaging data](https://doi.org/10.1016/j.cpc.2021.107983). *Computer Physics Communications*, 265, 107983.

The BibTeX citation is available in [CITATION.bib](CITATION.bib). The original MATLAB project and its development are credited to Vasileios Angelidakis, Sadegh Nadimi, and Stefano Utili at [vsangelidakis/SHAPE](https://github.com/vsangelidakis/SHAPE).

The package also implements descriptors and methods reported by Wadell (1932), Krumbein (1941), Zingg (1935), Potticary et al. (2015), Kong and Fonseca (2018), Angelidakis et al. (2022, *Powder Technology* 396, 689–695), and the surface orientation tensor of Bagi and Orosz (2020) and Orosz et al. (2021, *Powder Technology* 394, 312–325), as applicable.

## Validation

The [validation/](validation/) folder reproduces the verification of pySHAPE
against exact solutions (Platonic solids, ellipsoids, the torus of Table 3 of the
SHAPE paper, multi-sphere unions) and against the original MATLAB SHAPE on the
same meshes. See [validation/README.md](validation/README.md).

## Licence

pySHAPE extends SHAPE (© 2021 Vasileios Angelidakis, Sadegh Nadimi and Stefano Utili, Newcastle University, GPL-3.0) and, as a work based on it, is distributed under the GNU General Public License, version 3. See [LICENSE](LICENSE) for the licence terms and attribution.

### Logo and branding

The [pySHAPE wordmark](pyshape/static/pyshape-logo.svg) and
[particle icon](pyshape/static/pyshape-icon.svg) are new vector artwork created
for this project in 2026 and distributed under GPL-3.0-only with the repository.
They use a generic triangulated-particle theme, not a traced or edited copy of
the original SHAPE logo. The SVG files are the editable source artwork.

The upstream [SHAPE licence](https://github.com/vsangelidakis/SHAPE/blob/master/LICENSE)
is GPLv3. At the time of review (2026-10-20), no logo-specific licence or
trademark policy was found in the upstream README or figures directory.
GPLv3 permits modification of works covered by it, subject to its conditions,
but that alone does not establish that a particular logo is covered or clear
trademark rights. Section 7(e) explicitly permits withholding trademark rights.
Direct reuse or adaptation of the upstream mark should therefore be confirmed
with its rights holders before public branding use.

The pySHAPE name and artwork are not those of SHAPE and do not imply
endorsement by Newcastle University. This is a
record of the licensing checks made, not legal advice or trademark clearance.
