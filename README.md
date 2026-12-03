![pySHAPE: SHape Analyser for Particle Engineering](pyshape/static/pyshape-logo.svg)

# pySHAPE: SHape Analyser for Particle Engineering

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24004678.svg)](https://doi.org/10.5281/zenodo.24004678)

[Features](#features) · [Installation](#requirements-and-installation) · [Browser interface](#run-the-browser-interface) · [Quick start](#quick-start) · [Documentation](#documentation) · [Citation](#citation-and-acknowledgement) · [Licence](#licence)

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
  to the surface (algebraically, as SHAPE, or geometrically, which always gives
  an ellipsoid and hardly depends on the meshing)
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
- Batch analysis of a folder (`analyze_folder`, `pyshape-batch`), on several
  cores (`workers=N`, `--workers N`)
- Mesh reduction by quadric edge collapse (NumPy only), keeping the volume,
  centroid and inertia exactly if asked: before the analysis (`decimate=N`),
  as a function (`simplify_mesh`) and on the Simplify page of the browser
  interface, which compares the results of the full and the reduced mesh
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

![The Single particle page of the browser interface](docs/images/web-single.png)

The interface opens in your browser once the server is ready, and the window
that started it says where it runs: keep that window open while you use the
interface, and press Ctrl+C there to stop it. If port 8000 is in use, the first
free port after it is used and named in that message.

This command works from any folder. Do not run the file directly
(`python pyshape/web.py`): it is part of the package and fails with
`attempted relative import with no known parent package`.

The install also creates the shortcuts `pyshape-web` and
`pyshape-batch` (see [Batch analysis](docs/analysis.md#batch-analysis-of-a-folder)). If pip
warns that its `Scripts` folder "is not on PATH", either add that folder to
PATH or keep using the `python -m` commands above. If a package of the `web`
extra is missing, the command names it and gives the line that installs it
into the Python that ran it. Other problems: [Troubleshooting](docs/troubleshooting.md).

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

```python
from pyshape import analyze_file

result = analyze_file("particle.stl", units="mm")
print(result.values["surface_area"], result.values["volume"])
result.write_csv("particle_SHAPE.csv")
```

```bash
pyshape-batch path/to/folder --summary    # every particle file in a folder
pyshape-web                               # the browser interface
pyshape-voxel scan_folder --voxel-size 6.2 --units um --class sand:24000:34000
```

The tasks are explained in [Analysing particles](docs/analysis.md), and runnable
scripts, from one particle to a segmented µCT scan, are in [`examples/`](examples/README.md).

## Documentation

The [documentation](docs/README.md) is in the `docs/` folder:

| To | Read |
| --- | --- |
| analyse a file, a folder or arrays | [Analysing particles](docs/analysis.md) |
| use a tetrahedral mesh, a point cloud or another format | [Input formats](docs/formats.md) |
| check or close the gaps of an open mesh | [Open meshes and `pyshape-repair`](docs/open-meshes.md) |
| analyse the grains of a µCT scan or a labelled image | [µCT scans](docs/scans.md), and the step-by-step [tutorial](docs/tutorial-scan.md) |
| know the units, the inputs and what each output file contains | [Input and result contract](docs/results.md) |
| use the browser interface or call the HTTP API | [Browser interface and HTTP API](docs/http-api.md) |
| look up a result, a function, a command-line option or an endpoint | [Result keys](docs/result-keys.md), [Python API](docs/python-api.md), [Command-line tools](docs/cli.md), [HTTP endpoints](docs/http-endpoints.md) |
| understand the code, run the tests, make a release | [Architecture](docs/architecture.md), [Development](docs/development.md) |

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
same meshes, and measures the accuracy of voxel meshing and mesh reduction. The
results are summarised in [docs/validation.md](docs/validation.md); the scripts
are described in [validation/README.md](validation/README.md).

## Licence

pySHAPE © 2026 Lorenzo Pedrolli. It extends SHAPE (© 2021 Vasileios Angelidakis, Sadegh Nadimi and Stefano Utili, Newcastle University, GPL-3.0) and, as a work based on it, is distributed under the GNU General Public License, version 3. See [LICENSE](LICENSE) for the licence terms and attribution.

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

## Sections moved to `docs/`

Until version 0.3.0 this README held the whole manual. Links to its old sections land
here; each section is now on the page below.

| Former section | Now |
| --- | --- |
| <a id="project-layout"></a>Project layout | [architecture.md#repository-layout](docs/architecture.md#repository-layout) |
| <a id="analyze-a-file"></a>Analyze a file | [analysis.md#analyze-a-file](docs/analysis.md#analyze-a-file) |
| <a id="batch-analysis-of-a-folder"></a>Batch analysis of a folder | [analysis.md#batch-analysis-of-a-folder](docs/analysis.md#batch-analysis-of-a-folder) |
| <a id="analyze-arrays-or-call-individual-functions"></a>Analyze arrays or call individual functions | [analysis.md#analyze-arrays-or-call-individual-functions](docs/analysis.md#analyze-arrays-or-call-individual-functions) |
| <a id="get-the-surface-that-is-analysed"></a>Get the surface that is analysed | [analysis.md#get-the-surface-that-is-analysed](docs/analysis.md#get-the-surface-that-is-analysed) |
| <a id="reading-stl-files"></a>Reading STL files | [formats.md#reading-stl-files](docs/formats.md#reading-stl-files) |
| <a id="tetrahedral-meshes-and-point-clouds"></a>Tetrahedral meshes and point clouds | [formats.md#tetrahedral-meshes-and-point-clouds](docs/formats.md#tetrahedral-meshes-and-point-clouds) |
| <a id="open-meshes-and-pyshape-repair"></a>Open meshes and `pyshape-repair` | [open-meshes.md](docs/open-meshes.md) |
| <a id="from-ct-to-pyshape-scans-and-labelled-images"></a>From CT to pySHAPE: scans and labelled images | [scans.md](docs/scans.md) |
| <a id="input-and-result-contract"></a>Input and result contract | [results.md](docs/results.md) |
| <a id="optional-http-api-and-html-gui"></a>Optional HTTP API and HTML GUI | [http-api.md](docs/http-api.md) |
| <a id="examples"></a>Examples | [development.md#examples](docs/development.md#examples) |
| <a id="tests"></a>Tests | [development.md#tests](docs/development.md#tests) |
| <a id="checking-that-existing-behaviour-is-preserved"></a>Checking that existing behaviour is preserved | [development.md#checking-that-existing-behaviour-is-preserved](docs/development.md#checking-that-existing-behaviour-is-preserved) |
| <a id="building-and-publishing"></a>Building and publishing | [development.md#building-and-publishing](docs/development.md#building-and-publishing) |
