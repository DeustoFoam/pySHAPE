---
hide:
  - navigation
  - toc
---

# pySHAPE { .pyshape-hidden }

<p class="pyshape-lead">Size and shape of particles from 3D meshes, point clouds and µCT scans.
A Python library, command-line tools and a browser interface that run on your computer,
extending <a href="https://github.com/vsangelidakis/SHAPE">SHAPE</a> (Angelidakis et al., 2021).</p>

![pySHAPE reads triangle and tetrahedral meshes, point clouds and µCT scans, from Python, the command line or the browser, and gives S, I, L from boxes and ellipsoids, volume, area, inertia, sphericity, convexity and form classes; here the Zingg diagram of 225 grains of a sand scan](images/graphical-abstract.png){ .pyshape-hero }

[Install](installation.md){ .md-button .md-button--primary }
[Tutorial: particles](tutorial-particles.md){ .md-button }
[Tutorial: a µCT scan](tutorial-scan.md){ .md-button }
[Python tutorial](tutorial-python.md){ .md-button }
[Examples](examples.md){ .md-button }
[GitHub](https://github.com/DeustoFoam/pySHAPE){ .md-button }

<div class="grid cards" markdown>

-   **One particle or thousands**

    ---

    A mesh file, a folder of them, or the grains of a scan: the same descriptors, in a
    table or a CSV file, with histograms and the Zingg diagram.
    [Analysing particles](analysis.md)

-   **µCT scans to grains**

    ---

    Greyscale slices are segmented into grains, also scans larger than the memory,
    and each grain is meshed and analysed.
    [µCT scans](scans.md)

-   **Principal dimensions, several ways**

    ---

    S, I, L from the PCA box, minimum-volume and other oriented boxes, and three
    equivalent ellipsoids, with what each one means.
    [Descriptor guide](descriptors.md)

-   **Browser, Python or command line**

    ---

    `pyshape-web` opens the pages in your browser; the library and
    `pyshape-batch` do the same in scripts. Nothing leaves your computer.
    [Browser interface](http-api.md)

-   **Checked against exact answers**

    ---

    Exact solutions, the original SHAPE to round-off, and studies of voxel
    meshing and mesh reduction.
    [Validation](validation.md)

-   **Open source, citable**

    ---

    GPL-3.0, one archived version per release on Zenodo, one version of this
    documentation per release.
    [Citation](citation.md)

</div>

## In five lines

Without Python, the portable archive of each
[release](https://github.com/DeustoFoam/pySHAPE/releases) needs no installation: unpack it
and start `start.bat` (Windows) or `./start.sh` (Linux). With Python 3.12 or later, in a virtual environment:

```bash
python -m pip install "pyshape[web,mesh,analysis,voxel] @ https://github.com/DeustoFoam/pySHAPE/archive/refs/tags/v0.4.1.zip"
pyshape-web          # the browser interface
```

```python
from pyshape import analyze_file

result = analyze_file("particle.stl", units="mm")
print(result.values["volume"], result.values["zingg_SI"], result.values["zingg_IL"])
```

[Installation](installation.md) explains the virtual environment, a downloaded archive, a git clone and the extras, and
[Choosing the settings](settings.md) says which settings to use. The source code, issues
and releases are on [GitHub](https://github.com/DeustoFoam/pySHAPE); this site has one
version of the documentation per release (menu at the top).

## The browser interface

![The Single particle page: a particle analysed with the minimum-volume box, its results by group and the rotating preview](images/web-single.png)

## All pages

### Using pySHAPE

| Page | Content |
| --- | --- |
| [Installation](installation.md) | The portable archive for Windows and Linux, one `pip install` command, a downloaded archive, a git clone, the extras, updating. |
| [Tutorial: particles in the browser](tutorial-particles.md) | One particle on the Single particle page and a folder on the Batch page: settings, results, preview, charts and CSV files, one picture per step. |
| [Coming from SHAPE](from-shape.md) | SHAPE's workflow, options and results mapped to pySHAPE, and what differs. |
| [Tutorial: a Python workflow](tutorial-python.md) | One particle, a folder, a table, plots, form classes and cavities, in code. |
| [Tutorial: a labelled image in Python](tutorial-labelled.md) | The grains of a labelled image and of a greyscale scan, in code. |
| [Examples gallery](examples.md) | One card per script in `examples/`, with a picture and its output. |
| [Analysing particles](analysis.md) | One file, a folder (batch), arrays, and the analysed surface. |
| [Choosing the settings](settings.md) | Which units, `axes`, `cavities`, smoothing, mesh reduction and scan settings to use, case by case. |
| [Input formats](formats.md) | STL, other mesh formats, tetrahedral meshes and point clouds. |
| [Open meshes and `pyshape-repair`](open-meshes.md) | The diagnosis of gaps and holes, and the repair command. |
| [Tutorial: a µCT scan, step by step](tutorial-scan.md) | The synthetic scan on the Scan page, from the slices to the form classes, one picture per step. |
| [µCT scans and labelled images](scans.md) | Segmentation of a scan, grains, the Scan page and `pyshape-voxel`. |
| [Mesh reduction and the Simplify page](simplify.md) | When and how to reduce dense meshes, keeping volume, centroid and inertia; what changes with the face count. |
| [Input and result contract](results.md) | Units, the input conditions, what each output file contains. |
| [Descriptor guide](descriptors.md) | Boxes, the Zingg diagram and form classes, C, F, E, meshing of voxels and ellipsoids, in figures. |
| [Browser interface and HTTP API](http-api.md) | The local server, its pages and how to call it from other programs. |
| [Glossary](glossary.md) | Short definitions of the terms of the documentation, with links. |
| [Troubleshooting](troubleshooting.md) | Installation problems, Python 3.15, `UnicodeEncodeError`, open meshes, memory of large scans. |
| [Validation](validation.md) | Exact solutions, the comparison with SHAPE, and the accuracy of voxel meshing and mesh reduction. |

### Reference (generated from the code)

| Page | Content |
| --- | --- |
| [Result keys](result-keys.md) | Every result, control and axes method, with formula and references. |
| [Python API](python-api.md) | Every public function and class, with its signature. |
| [Command-line tools](cli.md) | The options of `pyshape-batch`, `pyshape-repair`, `pyshape-voxel` and `pyshape-web`. |
| [HTTP endpoints](http-endpoints.md) | Every endpoint of the local server. |

### Developing pySHAPE

| Page | Content |
| --- | --- |
| [Architecture](architecture.md) | The layers, the flow from a file or a scan to a result, the modules and the repository layout. |
| [Development](development.md) | Examples, tests, releases, the documentation site, and where a change goes. |

The scripts that reproduce the validation are in [`validation/`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md); the
results are summarised in [Validation](validation.md).

## About

[Citation and acknowledgement](citation.md) · [Changelog](changelog.md) ·
[Licence (GPL-3.0)](https://github.com/DeustoFoam/pySHAPE/blob/main/LICENSE)
