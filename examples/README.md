# Examples

Short scripts that each show one complete task with the pySHAPE Python
library, from reading the data to using the results. Read them in order: each
builds on the ones before it. They use only the data in
[`assets/`](assets), need nothing downloaded, and print the same numbers on
every run.

Install pySHAPE with the extras an example needs, then run it from the
repository root:

```bash
python -m pip install -e ".[analysis,mesh,voxel]"   # covers every example
python examples/01_single_particle.py
```

| # | Example | What it shows | Extras |
|---|---|---|---|
| 1 | [01_single_particle.py](01_single_particle.py) | Read an STL file, analyse it, print the results with their units, save the CSV | `analysis` |
| 2 | [02_units_and_boxes.py](02_units_and_boxes.py) | Input and output units; S, I, L from every box and ellipsoid method, on a rotated particle | `analysis` |
| 3 | [03_batch_folder.py](03_batch_folder.py) | Analyse a folder, write the summary CSV, read it back (csv module, or pandas if installed) | `analysis` |
| 4 | [04_cavities_and_convex_hull.py](04_cavities_and_convex_hull.py) | Nested shells filled or kept as cavities (porosity); the convex hull analysed as a particle | `analysis,mesh` |
| 5 | [05_labelled_image.py](05_labelled_image.py) | The grains of a labelled 3D image (`load_labels`, `analyze_labels`), with STL export | `voxel` |
| 6 | [06_segment_a_scan.py](06_segment_a_scan.py) | Segment a greyscale µCT scan by grey-level classes (`segment_volume`), check the grains, analyse them | `voxel` |
| 7 | [07_whole_scan_in_blocks.py](07_whole_scan_in_blocks.py) | A scan larger than the memory: blocks within a budget, labels on disk, progress, stop, parallel analysis | `voxel` |
| 8 | [08_results_in_code.py](08_results_in_code.py) | `AnalysisResult` in code (values, units, errors, warnings, dict, CSV); filter particles; D10/D50/D90 | `analysis,mesh` |

Each script starts with a short description: what it shows, the data it uses,
the extras it needs and the output to expect. Files are written to
`examples/output/<example name>/` (not tracked by git); change `OUTPUT` at
the top of a script to write elsewhere.

`tests/test_examples.py` runs every example, so they keep working as the
library changes. An example whose extras are not installed is skipped.

## Data

- [`assets/synthetic/`](assets/synthetic/README.md): 14 synthetic particles
  (binary STL) with known answers: sphere, ellipsoid, cuboid, torus, rough
  particle, a clump, open surfaces and solids with cavities.
- [`assets/synthetic_scan/`](assets/synthetic_scan/README.md): a small
  greyscale µCT scan (80 TIFF slices) of grains of known size, and its exact
  labelled image.

## Other scripts

| Script | Purpose |
|---|---|
| `stl_area_and_orientation.py`, `tetra_volume_inertia.py`, `form_metrics_demo.py` | Single low-level functions (area, orientation tensor, tetrahedral inertia, form indices) |
| `shapes_gallery.py`, `util_meshes.py` | Area and orientation tensor of simple shapes (cube, icosahedron, sphere, ellipsoid), and the helpers that build them |
| `gui_shape_viewer.py` | Starts the desktop viewer (`pyshape.gui`) |
| `make_synthetic_assets.py`, `make_synthetic_scan.py` | Regenerate the data in `assets/` |
