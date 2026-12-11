![pySHAPE: SHape Analyser for Particle Engineering](https://raw.githubusercontent.com/DeustoFoam/pySHAPE/main/pyshape/static/pyshape-logo.svg)

# pySHAPE: SHape Analyser for Particle Engineering

[![Documentation](https://img.shields.io/badge/docs-deustofoam.github.io%2FpySHAPE-blue)](https://deustofoam.github.io/pySHAPE/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24004678.svg)](https://doi.org/10.5281/zenodo.24004678)

**[Documentation site](https://deustofoam.github.io/pySHAPE/)** · [Install](#install) · [Browser interface](#run-the-browser-interface) · [Quick start](#quick-start) · [Features](#features) · [Documentation](#documentation) · [Citation](#citation-and-acknowledgement) · [Licence](#licence)

pySHAPE extends SHAPE, the SHape Analyser for Particle Engineering by Vasileios Angelidakis, Sadegh Nadimi and Stefano Utili ([Computer Physics Communications 2021](https://doi.org/10.1016/j.cpc.2021.107983)), to Python. It is built on SHAPE and adds further descriptors and input formats, µCT scans, a browser interface and a Python library. See the [SHAPE repository](https://github.com/vsangelidakis/SHAPE) for the MATLAB toolbox and its history.

The Python package provides tools for 3D particle geometry and form analysis. It does not yet include every feature of the MATLAB toolbox.

**The documentation is at <https://deustofoam.github.io/pySHAPE/>**: installation, tutorials for the browser interface and µCT scans, guides to the settings and the descriptors, and the reference of every result, function, command-line option and endpoint, one version per release.

![pySHAPE reads meshes, point clouds and µCT scans and gives the size and form of each particle: S, I, L from boxes and ellipsoids, volume, area, inertia, sphericity, convexity and form classes, here of 225 grains of a sand scan](https://raw.githubusercontent.com/DeustoFoam/pySHAPE/main/docs/images/graphical-abstract.png)

## Install

**Without Python:** download the portable archive from the latest
[release](https://github.com/DeustoFoam/pySHAPE/releases) and unpack it anywhere. On
Windows (`pySHAPE-<version>-windows-….zip`) double-click `start.bat`; on Linux
(`pySHAPE-<version>-linux-x86_64-….tar.gz`) run `./start.sh` in a terminal. The browser
interface opens; nothing else is installed.

**With Python 3.12 or later** (Windows, macOS, Linux; git is not needed):

```bash
python3 -m venv .venv          # once; Windows: python -m venv .venv
. .venv/bin/activate           # Windows: .venv\Scripts\activate
python -m pip install "pyshape-particles[web,mesh,analysis,voxel]"
pyshape-web                    # opens the browser interface
```

On PyPI pySHAPE is [`pyshape-particles`](https://pypi.org/project/pyshape-particles/); it is
imported as `pyshape`. Not `pip install pyshape`: that is a different project. [Installation](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/installation.md) covers a downloaded `.zip` or `.tar.gz`, a
git clone, fewer extras and updating.

### Run the browser interface

```bash
pyshape-web              # or: python -m pyshape.web; opens http://127.0.0.1:8000
```

![The Single particle page of the browser interface](https://raw.githubusercontent.com/DeustoFoam/pySHAPE/main/docs/images/web-single.png)

Keep the window that started it open while you use the interface, and press Ctrl+C
there to stop it.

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

The tasks are explained in [Analysing particles](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md), and runnable
scripts, from one particle to a segmented µCT scan, are in [`examples/`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/README.md).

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

## Documentation

The documentation is published at **<https://deustofoam.github.io/pySHAPE/>**, one
version per release; its source is the [`docs/`](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/README.md) folder:

| To | Read |
| --- | --- |
| install pySHAPE, its extras or the portable archive | [Installation](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/installation.md), [Troubleshooting](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/troubleshooting.md) |
| analyse a file, a folder or arrays | [Analysing particles](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md) |
| use a tetrahedral mesh, a point cloud or another format | [Input formats](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/formats.md) |
| check or close the gaps of an open mesh | [Open meshes and `pyshape-repair`](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/open-meshes.md) |
| analyse the grains of a µCT scan or a labelled image | [µCT scans](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/scans.md), and the step-by-step [tutorial](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/tutorial-scan.md) |
| know the units, the inputs and what each output file contains | [Input and result contract](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/results.md) |
| use the browser interface or call the HTTP API | [Browser interface and HTTP API](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/http-api.md) |
| look up a result, a function, a command-line option or an endpoint | [Result keys](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/result-keys.md), [Python API](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/python-api.md), [Command-line tools](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/cli.md), [HTTP endpoints](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/http-endpoints.md) |
| understand the code, run the tests, make a release | [Architecture](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/architecture.md), [Development](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/development.md) |

## Citation and acknowledgement

If you use pySHAPE, please cite the software release you used (see
[CITATION.cff](https://github.com/DeustoFoam/pySHAPE/blob/main/CITATION.cff); a Zenodo DOI is minted for every GitHub release)
and the SHAPE paper, which pySHAPE extends:

Angelidakis, V., Nadimi, S. and Utili, S., 2021. [SHape Analyser for Particle Engineering (SHAPE): Seamless characterisation and simplification of particle morphology from imaging data](https://doi.org/10.1016/j.cpc.2021.107983). *Computer Physics Communications*, 265, 107983.

The BibTeX citation is available in [CITATION.bib](https://github.com/DeustoFoam/pySHAPE/blob/main/CITATION.bib). The original MATLAB project and its development are credited to Vasileios Angelidakis, Sadegh Nadimi, and Stefano Utili at [vsangelidakis/SHAPE](https://github.com/vsangelidakis/SHAPE).

The package also implements descriptors and methods reported by Wadell (1932), Krumbein (1941), Zingg (1935), Potticary et al. (2015), Kong and Fonseca (2018), Angelidakis et al. (2022, *Powder Technology* 396, 689–695), and the surface orientation tensor of Bagi and Orosz (2020) and Orosz et al. (2021, *Powder Technology* 394, 312–325), as applicable.

## Validation

The [validation/](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/) folder reproduces the verification of pySHAPE
against exact solutions (Platonic solids, ellipsoids, the torus of Table 3 of the
SHAPE paper, multi-sphere unions) and against the original MATLAB SHAPE on the
same meshes, and measures the accuracy of voxel meshing and mesh reduction. The
results are summarised in [docs/validation.md](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/validation.md); the scripts
are described in [validation/README.md](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md).

## Licence

pySHAPE © 2026 Lorenzo Pedrolli. It extends SHAPE (© 2021 Vasileios Angelidakis, Sadegh Nadimi and Stefano Utili, Newcastle University, GPL-3.0) and, as a work based on it, is distributed under the GNU General Public License, version 3. See [LICENSE](https://github.com/DeustoFoam/pySHAPE/blob/main/LICENSE) for the licence terms and attribution.

### Logo and branding

The [pySHAPE wordmark](https://raw.githubusercontent.com/DeustoFoam/pySHAPE/main/pyshape/static/pyshape-logo.svg) and
[particle icon](https://raw.githubusercontent.com/DeustoFoam/pySHAPE/main/pyshape/static/pyshape-icon.svg) are new vector artwork created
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
| <a id="project-layout"></a>Project layout | [architecture.md#repository-layout](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/architecture.md#repository-layout) |
| <a id="analyze-a-file"></a>Analyze a file | [analysis.md#analyze-a-file](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md#analyze-a-file) |
| <a id="batch-analysis-of-a-folder"></a>Batch analysis of a folder | [analysis.md#batch-analysis-of-a-folder](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md#batch-analysis-of-a-folder) |
| <a id="analyze-arrays-or-call-individual-functions"></a>Analyze arrays or call individual functions | [analysis.md#analyze-arrays-or-call-individual-functions](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md#analyze-arrays-or-call-individual-functions) |
| <a id="get-the-surface-that-is-analysed"></a>Get the surface that is analysed | [analysis.md#get-the-surface-that-is-analysed](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/analysis.md#get-the-surface-that-is-analysed) |
| <a id="reading-stl-files"></a>Reading STL files | [formats.md#reading-stl-files](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/formats.md#reading-stl-files) |
| <a id="tetrahedral-meshes-and-point-clouds"></a>Tetrahedral meshes and point clouds | [formats.md#tetrahedral-meshes-and-point-clouds](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/formats.md#tetrahedral-meshes-and-point-clouds) |
| <a id="open-meshes-and-pyshape-repair"></a>Open meshes and `pyshape-repair` | [open-meshes.md](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/open-meshes.md) |
| <a id="from-ct-to-pyshape-scans-and-labelled-images"></a>From CT to pySHAPE: scans and labelled images | [scans.md](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/scans.md) |
| <a id="input-and-result-contract"></a>Input and result contract | [results.md](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/results.md) |
| <a id="optional-http-api-and-html-gui"></a>Optional HTTP API and HTML GUI | [http-api.md](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/http-api.md) |
| <a id="examples"></a>Examples | [development.md#examples](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/development.md#examples) |
| <a id="tests"></a>Tests | [development.md#tests](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/development.md#tests) |
| <a id="checking-that-existing-behaviour-is-preserved"></a>Checking that existing behaviour is preserved | [development.md#checking-that-existing-behaviour-is-preserved](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/development.md#checking-that-existing-behaviour-is-preserved) |
| <a id="building-and-publishing"></a>Building and publishing | [development.md#building-and-publishing](https://github.com/DeustoFoam/pySHAPE/blob/main/docs/development.md#building-and-publishing) |
