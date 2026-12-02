# pySHAPE documentation

The [README](../README.md) introduces the project and explains the installation. The pages
below explain how to use it and how it is built.

## Using pySHAPE

| Page | Content |
| --- | --- |
| [Analysing particles](analysis.md) | One file, a folder (batch), arrays, and the analysed surface. |
| [Input formats](formats.md) | STL, other mesh formats, tetrahedral meshes and point clouds. |
| [Open meshes and `pyshape-repair`](open-meshes.md) | The diagnosis of gaps and holes, and the repair command. |
| [µCT scans and labelled images](scans.md) | Segmentation of a scan, grains, the Scan page and `pyshape-voxel`. |
| [Input and result contract](results.md) | Units, the input conditions, what each output file contains. |
| [Browser interface and HTTP API](http-api.md) | The local server, its pages and how to call it from other programs. |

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
| [Development](development.md) | Examples, tests, releases, and where a change goes. |
| [Code audit](audit.md) | `tools/audit.py` and the baseline. |

Validation against exact solutions and the original SHAPE: [`validation/`](../validation/README.md).
