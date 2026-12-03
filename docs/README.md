# pySHAPE

pySHAPE measures the size and the shape of particles from 3D data: triangle meshes
(STL, OBJ, PLY, ...), tetrahedral meshes, point clouds, and the grains of µCT scans
and labelled images. It is a Python library, command-line tools and a browser
interface running on your computer, extending
[SHAPE](https://github.com/vsangelidakis/SHAPE) (Angelidakis et al., 2021): volume,
surface area, inertia, principal dimensions S, I, L by several methods, sphericity,
convexity, form indices and classes, the surface orientation tensor and roughness.

![The Single particle page of the browser interface](images/web-single.png)

## Start here

```bash
python -m pip install "pyshape[web,mesh,analysis] @ git+https://github.com/DeustoFoam/pySHAPE.git"
pyshape-web          # the browser interface
```

```python
from pyshape import analyze_file

result = analyze_file("particle.stl", units="mm")
print(result.values["volume"], result.values["zingg_SI"], result.values["zingg_IL"])
```

[Installation](installation.md) explains the extras and the portable zip for Windows.
Two tutorials walk through the browser interface: [particles](tutorial-particles.md)
(one file, then a folder) and a [µCT scan](tutorial-scan.md) (from the slices to the
grains), and [Choosing the settings](settings.md) says which settings to use.
The source code, issues and releases are on
[GitHub](https://github.com/DeustoFoam/pySHAPE); this site has one version of the
documentation per release (menu at the top).

## Using pySHAPE

| Page | Content |
| --- | --- |
| [Installation](installation.md) | Python, the virtual environment, the extras, the browser interface, the portable zip. |
| [Tutorial: particles in the browser](tutorial-particles.md) | One particle on the Single particle page and a folder on the Batch page: settings, results, preview, charts and CSV files, one picture per step. |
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
| [Troubleshooting](troubleshooting.md) | Installation problems, Python 3.15, `UnicodeEncodeError`, open meshes, memory of large scans. |
| [Validation](validation.md) | Exact solutions, the comparison with SHAPE, and the accuracy of voxel meshing and mesh reduction. |

## Reference (generated from the code)

| Page | Content |
| --- | --- |
| [Result keys](result-keys.md) | Every result, control and axes method, with formula and references. |
| [Python API](python-api.md) | Every public function and class, with its signature. |
| [Command-line tools](cli.md) | The options of `pyshape-batch`, `pyshape-repair`, `pyshape-voxel` and `pyshape-web`. |
| [HTTP endpoints](http-endpoints.md) | Every endpoint of the local server. |

## Developing pySHAPE

| Page | Content |
| --- | --- |
| [Architecture](architecture.md) | The layers, the flow from a file or a scan to a result, the modules and the repository layout. |
| [Development](development.md) | Examples, tests, releases, the documentation site, and where a change goes. |

The scripts that reproduce the validation are in [`validation/`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md); the
results are summarised in [Validation](validation.md).

## About

[Citation and acknowledgement](citation.md) · [Changelog](changelog.md) ·
[Licence (GPL-3.0)](https://github.com/DeustoFoam/pySHAPE/blob/main/LICENSE)
