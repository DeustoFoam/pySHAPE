# Changelog

All notable changes to pySHAPE. Versions follow the tags of the GitHub
repository; each release is archived on Zenodo (all versions:
https://doi.org/10.5281/zenodo.24004678).

## Unreleased

- A `full` extra: `pip install "pyshape-particles[full]"` is `[web,mesh,analysis,voxel]`; the
  installation commands of the README and the documentation use it.
- The version selector of the documentation site shows the full version of a release
  (`0.4.2 (latest)`) instead of `0.4`.

- A `pyshape` command (and `python -m pyshape`): `pyshape` or `pyshape --help` lists the four
  tools, `pyshape --version` prints the version, and `pyshape batch FOLDER` (also `repair`,
  `voxel`, `web`) starts the tool, the same as `pyshape-batch FOLDER`. Before, typing `pyshape`
  gave "command not found".

## 0.4.2 (2026-12-11)

The first release on PyPI, as `pyshape-particles`: `pip install pyshape-particles`.

- The distribution is renamed from `pyshape` (another project on PyPI) to
  `pyshape-particles`; the import name stays `pyshape`. Updating an installation of 0.4.1 or
  earlier: `pip uninstall pyshape` first.
- Publishing a GitHub release uploads it to PyPI (`.github/workflows/publish.yml`).
- The batch and simplify pages have a "Processes" field: with more than one, the page sends
  that many files at once and `/api/analyze` and `/api/simplify` (new form field `parallel`)
  process them in a pool of worker processes. Results are identical.
- The simplify page draws up to 50 000 faces of each mesh, the full and the reduced one
  (before: 5000 of the full mesh, and of the reduced one 5000 above 20 000 faces); the captions give the number drawn.
- A portable Linux archive (x86-64, glibc 2.28 or later) beside the Windows zip:
  `pySHAPE-<version>-linux-x86_64-python<version>.tar.gz`, with a standalone CPython and every
  extra; unpack it and run `./start.sh`. Both archives are built and smoke-tested for each release
  (`tools/portable/build.py --target linux`), and hold final releases of their dependencies only
  (since numpy 2.6.0rc1, pip would choose it, as manifold3d's `numpy>=1.26.0b1` allows pre-releases).
- Installation, in the README and the documentation, starts with the easiest way: the portable
  zip on Windows, then one `pip install` command (no git needed); a downloaded
  `.zip` or `.tar.gz` and a git clone follow. The tutorials no longer give
  `pip install "pyshape[...]"`, which installs an unrelated project of that name on PyPI.

## 0.4.1 (2026-12-04)

The documentation site (home page, tutorials, glossary, SHAPE guide, examples gallery),
and fixes found while writing it: the resolution warning of voxel grains, the help of the
Zingg diagram, the examples, integer counts, and `.3mf` files.

### Added
- The single-particle preview shows the points of a point cloud (`.xyz`, `.pts`) as dots
  inside their convex hull. The synthetic assets include two point clouds (a sphere and a
  rough cube).
- Installation guide: an "Updating" section (upgrade in place with pip to a release tag;
  following `main`, where pip keeps the old code while the version number is unchanged;
  a checkout; the portable zip).
- Home page of the documentation site redesigned: a graphical abstract (also in the README
  and the article; its figure of the form classes uses 225 grains of a sand scan), buttons
  to the installation and the tutorials, and cards for the main features. The site's
  header and tabs, links and buttons use the colours of the browser interface and the logo.
  Screenshots of the four pages recaptured with the current header.
- Examples gallery (`docs/examples.md`): one card per script in `examples/`, with a
  picture, what it shows, the extras it needs, the command and part of its output, and
  pictures of the synthetic particles and scan; the pictures are made by
  `tools/make_gallery.py`.
- Documentation site (#59): `docs/` is published at
  <https://deustofoam.github.io/pySHAPE/> with MkDocs Material, one version per release
  (mike): `main` as "dev", each release tag as "X.Y" and "latest". Pull requests build it
  in strict mode (`.github/workflows/docs.yml`). New pages: Installation (moved from the
  README, which keeps a short version), Citation, Changelog. Links from `docs/` to other
  files of the repository are GitHub URLs, checked by `tests/test_docs.py`.
- Settings guide (`docs/settings.md`): which units, `axes`, `cavities`,
  `convex_hull`, `classification`, `smoothing` and `decimate` to use, and for scans the
  voxel size, meshing, minimum grain size, border grains and watershed `h`; a table by
  case (scanner STL, batch, DEM clumps, hollow particles, µCT grains, coarse meshes,
  comparison with SHAPE), with measured times of every `axes` method.
- Guide to mesh reduction and the Simplify page (`docs/simplify.md`, #48): when a
  reduction pays off (dense smooth meshes, not voxel meshes of convex grains), how the
  quadric edge collapse and the exact correction of volume, centroid and inertia work,
  what changes with the face count (the validation study, per number of faces), and how
  to use it from Python (`simplify_mesh`, `decimate=N`), `pyshape-batch --decimate` and
  the pages, with three pictures made by `tools/capture_screenshots.py guide`.
- Tutorial for the Single particle and Batch pages (`docs/tutorial-particles.md`): one
  particle (settings, results table, preview, Zingg diagram, CSV file, and S, I, L of a
  box by four methods) and the folder of synthetic particles (table with the warnings of
  the open meshes, histograms with D10/D50/D90, Zingg diagram, zip of results), one
  picture per step, made by `tools/capture_screenshots.py particles` (which prints every
  value the tutorial quotes; pictures stored with 256 colours, about 400 KiB in all).
- Page for users of the MATLAB SHAPE toolbox (`docs/from-shape.md`): SHAPE's workflow,
  options and results mapped to pySHAPE (Python, command line, browser), the differences
  in defaults and conventions, what each program has that the other lacks, and how the two
  were compared.
- Glossary (`docs/glossary.md`): short definitions of the terms of the documentation
  (S, I, L, the boxes and ellipsoids, sphericities, convexity, C, F, E, form classes, mesh,
  cavity and scan terms, D10/D50/D90), each with a link to the page that explains it.
- Python tutorial (`docs/tutorial-python.md`): one particle (units, `axes`, `values`,
  unavailable values and their reasons, `to_dict`, `to_csv`), a folder with
  `analyze_folder`, a table without pandas, a Zingg diagram and a histogram with
  matplotlib, form classes, cavities and the convex hull; every block is run by
  `tests/test_doc_snippets.py`, except the plot, which needs matplotlib.
- Tutorial for labelled images in Python (`docs/tutorial-labelled.md`): the labels of the
  synthetic scan (voxel size, `analyze_labels`, volumes against the exact spheres, border
  grains, meshing and smoothing compared, STL export), then the greyscale scan segmented
  in code (`segment_volume`, a check against the exact labels, `meshing="grey"`, blocks
  with `segment_source`). `tests/test_doc_snippets.py` runs it on a copy of
  `examples/assets/synthetic_scan` (`scan/`), and skips a page whose
  `<!-- snippets need: ... -->` modules are not installed.

### Changed
- Browser pages: the **Documentation** link of the navigation opens the documentation
  site in the version of the installed pySHAPE (`https://deustofoam.github.io/pySHAPE/X.Y/`)
  instead of the interactive API reference, which moves to the menu under the pySHAPE
  title ("HTTP API of this server").

### Fixed
- The help of the Zingg diagram (`GET /api/descriptors`, the "?" of the charts) gave the
  axes swapped; it now says S/I across and I/L up, as the chart is drawn.
- `validation/shape_crosscheck.m` takes the top folder of a SHAPE checkout: the current
  SHAPE repository has no `Matlab` folder any more (older checkouts are still accepted).
- Examples: `stl_area_and_orientation.py` no longer falls back to a file that does not
  exist or prints an absolute path; the four small examples run on the installed package
  (no `sys.path` changes) and have docstrings; `form_metrics_demo.py` names the values of
  `form_functions_1`/`form_functions_2` and uses a unit cube (it printed a Wadell
  sphericity of 3.05 for impossible inputs); the docstrings of examples 02 and 06 list
  the geometric ellipsoid and explain the small-grain warnings.
- The resolution warning of grains takes Taubin smoothing into account, with the limits of
  the validation study: the mask is reliable from 40 voxels across with 10 passes and from
  30 with 20 (it warned below 50 whatever the smoothing), and the grey surface from 30
  once smoothed (from 20 without). New `pyshape.voxel.min_voxels_across(meshing, smoothing)`.
- The meshing recorded for grains meshed from the mask no longer says "no smoothing",
  which contradicted the smoothing recorded next to it; it says "(not blurred)".
- `meshing="grey"` without a scan explains that a `Segmentation` keeps the grey settings
  but not the scan; docs/scans.md says that `scan=` is always needed in Python.
- Counts (`n_vertices`, `n_faces`, `n_cavities`) are integers, no longer floats such as
  `0.0`; the unavailable cavity results read "cavities are filled with cavities='fill'"
  (no nested brackets after "n/a"); the docstrings of `analyze_labels` and
  `write_label_meshes` say that the labels in STL names are zero-padded (`grain_0001.stl`).
- Reading `.3mf` files failed with "No module named 'lxml'" because the `mesh` and `web`
  extras did not install `lxml`, which trimesh needs for 3MF.
- Single particle page: the hint of the Zingg diagram still gave the orientation before
  #47 ("I/L across, S/I up"); it now says S/I across, I/L up, as the diagram draws it.

## 0.4.0 (2026-12-03)

Mesh reduction with exact volume, centroid and inertia, a geometric ellipsoid fit,
batches on several processor cores, regrouped browser settings, and the documentation
of #59 (descriptor guide, scan tutorial, troubleshooting, checked examples).

### Added
- The browser pages show the pySHAPE version next to the title; clicking the title opens
  a menu with links to the pySHAPE and original SHAPE GitHub pages. The API documentation
  link opens in a new tab so that a running analysis is never disturbed, and "extends
  SHAPE to Python" is removed from the banner.
- Documentation checks (#59): `tests/test_doc_snippets.py` runs the Python examples of
  the README and `docs/` (an example that needs e.g. a scan is marked
  `<!-- snippet: skip (reason) -->`); `python tools/make_reference.py --check --exact`
  compares every generated page byte by byte and prints the difference, run by a new
  "docs" CI job on Python 3.12. A pull-request template (docs, reference pages,
  changelog), a bug-report template and `CONTRIBUTING.md`. The README lists its former
  sections with their old anchors, so links to them land on a pointer to the new page.
- Documentation (#59): `docs/troubleshooting.md` (installation with
  `externally-managed-environment`, commands not on PATH, Python 3.15 without
  `manifold3d`, `UnicodeEncodeError` on Windows, open meshes, memory of large scans)
  and `docs/validation.md`, which summarises the validation (exact solutions, the
  comparison with SHAPE, voxel meshing, mesh reduction) with a convergence plot of the
  voxel study drawn by `validation/plot_voxel_resolution.py` (needs matplotlib). The
  table of the voxel study moved from `docs/scans.md` to the validation page, so its
  numbers are in one place.
- Scan tutorial (`docs/tutorial-scan.md`, #59): the synthetic scan of
  `examples/assets/synthetic_scan/` on the Scan page, from loading the slices to the
  charts, with one picture per step and the values the page shows (grey values of each
  material, grains found, results compared with the exact labels).
  `tools/capture_screenshots.py tutorial` makes the pictures by driving the page and
  prints those values.
- Descriptor guide (`docs/descriptors.md`, #59): PCA and minimum-volume boxes, the
  non-unique PCA box of a cube, the Zingg diagram with both classifications, the surface
  orientation tensor (C, F, E), the meshing of voxels (mask, blur, grey) and the three
  ellipsoids, in six figures drawn from synthetic particles by `tools/make_figures.py`
  (needs matplotlib, not a dependency), which also prints every number quoted.
- Geometric ellipsoid fit, `axes="geometric_ellipsoid"` (Python, `--axes`, the
  Single particle, Batch, Scan and Simplify pages, the HTTP API) and `geometric_ellipsoid(nodes,
  faces)`: S, I, L from the ellipsoid (centre, orientation, three positive semi-axes)
  that minimises the area-weighted mean square distance from the surface, measured
  along the line through its centre. Unlike the algebraic fit (`fitted_ellipsoid`, as
  SHAPE), it always gives an ellipsoid, works on meshes of fewer than nine vertices,
  and hardly depends on the meshing: the surface is sampled evenly over every triangle,
  so a 10 × 1 × 1 box of 8 vertices and its subdivisions all give a long semi-axis of
  6.52, where the algebraic fit gives 25 to 14 depending on the subdivision, or a
  hyperboloid (S, I, L unavailable) on elongated or flat particles such as cylinders.
  Needs SciPy (`pyshape[analysis]`); typically 20–200 ms per particle.
- Mesh reduction before the analysis (#48, step 1): `simplify_mesh(nodes, faces,
  target_faces)` reduces a triangle mesh by quadric edge collapse (Garland and Heckbert
  1997) in NumPy only, collapsing many independent edges per round; it keeps closed
  meshes closed and consistently oriented, keeps open-boundary and non-manifold edges,
  refuses collapses that change the topology or turn a face over, and gives the same
  mesh for the same input. `analyze_mesh(..., decimate=N)` and `analyze_file(...,
  decimate=N)` reduce a mesh with more than N faces after any smoothing; the result
  records `decimate` and `decimated_from`, the CSV a `decimation` row, and a warning
  says that the area-based descriptors depend on the face count. Measured: 600 068 →
  10 000 faces in about 8 s, 84 360 → 5 000 in about 1 s (one process).
- Exact properties after a reduction (#48, step 2): `simplify_mesh(...,
  preserve=("volume", "centroid", "inertia"))` corrects the reduced mesh to the volume,
  centroid and/or inertia tensor of the full mesh (to about 1e-12) by moving the
  vertices along the normals by a polynomial of degree 0 to 2 in position, found by
  Newton iterations on the exact moments (`match_properties`, `mesh_moments`). On an
  ellipsoid, volume and inertia together are matched to about 1e-5; a correction that
  would move the surface by more than 5 % of the particle size or leave more than 1e-4
  is not applied, and `correction_note` says why. `max_error` refuses collapses whose
  RMS distance to the original planes exceeds it. `decimate=N` in the analysis now keeps
  the volume, centroid and inertia (recorded as `decimation_kept` and in the CSV
  `decimation` row); the mesh is prepared (shells oriented, united or nested as
  `cavities` says) before it is reduced, so that these are the properties of the
  analysed solid also for meshes with several shells. `validation/simplify_study.py` measures the descriptors against
  the face count: the volume within 1 % and S, I, L within 2 % down to 1000 faces
  without the correction and 500 with it (`validation/results/simplify_faces.csv`,
  `simplify_min_faces.json`).
- Simplify page of the browser interface (#48, step 3, `/simplify`) and
  `POST /api/simplify`: reduce a folder of meshes (optionally with subfolders) or
  several files (each prepared as for the analysis, so shells are oriented and
  overlapping or nested shells united), keep volume, centroid and inertia,
  limit the surface error, compare every result of the full and the reduced mesh, see
  both meshes side by side, and download the reduced meshes (STL) with a summary, the
  comparison and the settings in a zip.
- Reduction before the analysis as an advanced option: a field under **More options**
  of the Single particle and Batch pages (`decimate` form field of `/api/analyze` and
  `/api/export`; the preview shows the reduced surface; the Batch settings file records
  it), `analyze_folder(decimate=N)` and `pyshape-batch --decimate N`. The other
  settings stay on the Simplify page.
- Batches on several cores: `analyze_folder(workers=N)` analyses N files at the same
  time in separate processes, with the same results, order and files as one process;
  `pyshape-batch --workers N` (default: all the cores but one). The settings file
  records the number of processes. Sixteen 84 k-face meshes with the minimum-volume
  box: 42.9 s in one process, 11.7 s in four, 8.2 s in eight (16 logical cores).
- Smoothing field on the Single particle and Batch pages (#44 follow-up): the
  `smoothing` form field of `/api/analyze` and `/api/export` applies Taubin passes
  before the analysis; the preview shows the smoothed surface, and the Batch
  settings file records it.

### Changed
- NumPy-style docstrings (Parameters, Attributes, Returns, Raises) for the public
  functions and classes (#59, item 7): units, array shapes, defaults, the extra each
  option needs and the errors raised. `docs/python-api.md` now shows these sections
  as lists under each signature, not only the first paragraph, and turns the RST
  markup of the docstrings into Markdown code (`tools/make_reference.py`).
- File and folder fields of the browser pages: the same buttons everywhere, **Choose
  folder**, **Choose files** or **Choose file**, with the selection next to them, instead
  of the browser's own buttons, whose text could not be changed (`static/file-picker.js`).
- Browser pages: the settings are grouped in the same order on every page: input,
  surface, measurement, output. The Scan page gets a step 6 **Meshing** (meshing,
  smoothing, border grains and the export of the meshes) and a step 8 **Output**;
  memory and processes of the segmentation are under **Performance**, and the
  Taubin smoothing and the convex-hull option under **More options**. "Smoothing σ" of the segmentation is
  now "Grey-value filter σ"; "Pores inside a grain" uses the wording of the other
  pages (nested shells, fill/keep). Element ids and the API are unchanged.
- The Scan page's **Export the grain meshes (STL)** uses the meshing chosen for the
  analysis (mask, blurred mask or grey values) instead of always the mask:
  `export_meshes` takes `meshing`, `blur_sigma`, `scan`, `grey_settings` and
  `ignored` as `analyze_labels` does, and the `/meshes` endpoint takes `meshing` and
  `blur_sigma`. Exported files remain unsmoothed.

### Deprecated
- Three internal helpers are no longer exported from `pyshape` (#70): `minimal_box`
  (use `min_volume_box`, `min_surface_area_box`, `min_sum_edges_box` or
  `oriented_box`), and `match_properties` and `mesh_moments` (the exact correction
  inside `simplify_mesh`). They remain in `pyshape.bounding` and `pyshape.simplify`;
  `pyshape.<name>` still works but emits a `DeprecationWarning` and will be removed
  before 1.0. Results are unchanged.

### Removed
- The code audit (#78): `tools/audit.py`, its baseline `tools/baseline/`,
  `tests/test_audit.py` and `docs/audit.md`. The unit tests already assert the results
  against exact, SHAPE or reference values, and the generated reference pages, checked
  in CI, show any change to a signature, default, export, command-line option or HTTP
  route as a diff. New `tests/test_csv_layout.py` pins the rows of a file's CSV and the
  header of the batch summary, which only the audit checked. `docs/development.md` now
  holds the "deprecate before removing" rule. Development tooling only: the package
  and its results are unchanged.

### Fixed
- Fitted ellipsoid (algebraic, `axes="fitted_ellipsoid"`): on a coarsely meshed
  cylinder the fitted quadric was an ellipsoid only by rounding, with semi-axes of
  about 1e7 times the particle, so S/I came out as 0 and the particle was drawn at
  (0, 0) on the Zingg diagram. A fit with a semi-axis over 10 times the largest
  distance from the centroid of the vertices to a vertex, or a centre beyond it, is now
  reported as unavailable ("degenerate"); exaggerated but finite fits (up to about 8
  times, for a 20 × 2 × 1 box) are unchanged.
- `docs/cli.md` named the batch tool `batch.py` in its usage line (on Python 3.12);
  the generated help now always shows the command names. Two examples in
  `docs/formats.md` and `docs/open-meshes.md` lacked their import.
- Single particle page: when S, I, L are unavailable (e.g. the fitted ellipsoid needs at
  least nine vertices, so it fails on a cuboid or tetrahedron of 8 or 4), the Zingg
  diagram drew the particle at S/I = I/L = 0 and classed it as bladed, because the
  null values were read as 0; it now says "No principal dimensions S, I, L." (the Batch
  and Scan charts already left such particles out).

## 0.3.1 (2026-12-02)

Meshing options for µCT grains and their validation study, Taubin smoothing,
tetrahedral meshes and point clouds as inputs, and the documentation in `docs/`.

### Added
- Documentation in `docs/` (#55): the README is now short and the detail moved into
  pages for each task, an architecture page with diagrams, a development guide
  ("where a change goes"), screenshots of the browser interface
  (`tools/capture_screenshots.py`), and four reference pages generated from the code
  by `tools/make_reference.py` (result keys, Python API, command-line tools, HTTP
  endpoints). `tests/test_docs.py` checks that the generated pages are current and that
  every relative link resolves. Docstrings added to six form functions.
- Tetrahedral meshes and point clouds as inputs, as in the original SHAPE
  (#49), with built-in readers and no new dependency: Gmsh `.msh` (ASCII 2
  and 4.1), Abaqus `.inp`, TetGen `.ele`/`.node` and medit `.mesh` give the
  boundary of their tetrahedra (`tetra_boundary`); `.xyz` and `.pts` point
  clouds give the convex hull of their points (`point_cloud_surface`, needs
  SciPy), with a warning that concavities are lost. Readers
  `builtin-volume-mesh` and `builtin-point-cloud`; `pyshape-batch` and the
  browser interface accept the new files (TetGen in the library and batch
  only).
- Taubin smoothing of the mesh before the analysis (#44): `smoothing=` (number
  of passes, 0 by default) in `analyze_mesh`, `analyze_file`, `analyze_folder`
  and `analyze_labels`, `--smoothing` in `pyshape-batch` and `pyshape-voxel`,
  and a field on the Scan page; `taubin_smooth` (NumPy only). Exported STL
  files are not smoothed. Recorded as `AnalysisResult.smoothing`, a CSV row
  and in the settings files.
- Meshing options for grains of 3D images (#44): `analyze_labels(...,
  meshing="mask" | "blur" | "grey")`, `pyshape-voxel --meshing`, and a choice
  on the Scan page. `blur` meshes the label mask blurred by a Gaussian
  (`blur_sigma`, 0.7 voxels); `grey` meshes the scan's grey values at each
  grain's surface level within one voxel of the label, following the label
  boundary at contacts with other grains (`mesh_grey`; needs a scan segmented
  by pySHAPE, or `scan=` and `grey_settings=`). The default stays `mask`.
- Validation study of voxel meshing (#43): `validation/voxel_study.py`, with
  its results in `validation/results/voxel_resolution*.csv` and
  `voxel_min_across.json`.

### Changed
- The warning for grains too small to be measured reliably now comes from the
  validation study (#43): from 50 voxels across with the default mask meshing
  (it was 10), 30 with `blur` and 20 with `grey`
  (`MIN_VOXELS_ACROSS_BY_MESHING`). More grains of existing scans get the
  warning; their results are unchanged.
- Zingg diagram (Batch and Scan pages, single particle) in the orientation of
  Angelidakis et al. (2022, Fig. 6): S/I (c/b) across and I/L (b/a) up, so
  flat particles are top left and elongated ones bottom right, as in the paper
  that defines the default form classes. Point readouts, the chart's text
  description and the help texts follow; the classes themselves are unchanged.

### Fixed
- Zingg diagram (Batch and Scan pages, single particle): the class names and
  counts are drawn over the points, with a wider halo, so that points no longer
  cover them (e.g. "Compact" in the top-right corner).
- `examples/assets/synthetic_scan/README.md`: the light class starts at 17 501
  (half-way between the pores and the light grains, as in examples 06 and 07),
  not 20 000, which cut the outer voxel layer off the light grains.

## 0.3.0 (2026-12-02)

Grains of µCT scans and labelled 3D images, from the scan to the descriptors; form
classes and result charts; the desktop interface removed.

### Removed
- The desktop (Tkinter) interface (#12): `pyshape/gui.py`, its helpers
  `pyshape/gui_core.py`, the `pyshape-gui` command, the `gui` extra
  (Matplotlib was used only there) and `examples/gui_shape_viewer.py`. The
  browser interface (`pyshape-web`) does everything it did, plus batch
  analysis, the Scan page and the result charts, and also runs locally and
  offline. pySHAPE is now used as a Python module (with the command-line tools)
  or through the browser interface and its HTTP API. Version 0.2.2
  (https://doi.org/10.5281/zenodo.24680471), the last one with the desktop
  interface, stays available and citable. Only the desktop interface opened
  text glTF (`.gltf`) files; the browser pages accept `.glb` only, because a
  `.gltf` file usually refers to separate files. The Python module and
  `pyshape-batch` still read `.gltf`. The help texts of its two controls of
  its own (Load, Avoid overwrite) are gone; the note that the mesh is never
  repaired is now in the help of the file control.

### New
- Grains of µCT scans and labelled 3D images (#1), with the new optional extra
  `voxel` (scikit-image, tifffile):
  - `pyshape.load_labels`, `VolumeSource` (folder of TIFF slices, multi-page
    TIFF or `.npy`, read lazily: sections, samples, regions) and
    `analyze_labels`: each label is meshed by marching cubes of its voxels
    (`mesh_label`), scaled by the voxel size (XY and Z) and analysed; per-grain
    `GrainResult` with voxel count, size in voxels and flags.
  - `pyshape.segment_volume` / `GreyClass` / `Segmentation`: grey-level
    classes (particle or ignore; several densities), Gaussian smoothing, a
    connectivity rule against noise, watershed separation of touching grains,
    class per grain from its interior median and per-grain surface level.
  - `pyshape-voxel`: one CSV per grain, summary, optional STL per grain with a
    JSON report and the labelled image.
  - Scan (µCT) page of the browser interface: slices uploaded one by one into a
    temporary job on the local server; Z/Y/X sections, grey value under the
    pointer, histogram, classes, region, segmentation preview with grain
    outlines, analysis and downloads (HTTP API under `/api/scan`).
    Optionally keeps each grain's mesh as STL; results are written to a working
    folder (default: `pySHAPE` inside the scan folder; Edge and Chrome) or
    downloaded as a zip. The grain meshes can also be exported right after the
    segmentation, before any analysis (`export_meshes`, `POST /api/scan/jobs/{id}/meshes`);
    `pyshape_settings.txt` goes with them and with the results: scan, region,
    voxel size, classes, segmentation and meshing settings, counts.
- Result charts on the Batch and Scan pages: next to the results table, a
  **Histograms** tab (distribution of any result, equivalent diameter by
  default, with n, mean, SD, median, minimum and maximum; stacked by grain class
  on the Scan page) and a **Zingg** tab (I/L against S/I with the four form
  classes and their counts). Plain canvas in the new `charts.js`, no libraries.
- Scan page: the histogram of grey values covers the whole range of the
  sample, in bins of whole grey values for integer scans (one per value for
  8-bit scans); values that are not numbers are skipped. 8- and 16-bit,
  signed 16-bit and float scans are supported; an 8-bit scan that is smooth or
  little noisy, or a signed one, is no longer taken for a labelled image (Scan
  page, `load_labels`, `pyshape-voxel`): the check also counts the regions of
  equal value (one per grain in a labelled image, many specks per grey value in
  a scan) and rejects negative values.
- Whole scans within a memory budget: a region that does not fit is segmented
  in blocks (`segment_source`, `plan_blocks`; `memory`/`--memory`/*Memory
  limit*), with a margin sized from the grains, each grain written by the block
  holding its centroid, blocks redone with a wider margin when a grain reaches
  the margin, and the background level of `refine_levels` from a pass over the
  whole region. Labels and the ignored mask can be memory maps on disk; the
  Scan page and `pyshape-voxel` keep them there. Labelled images are copied to
  disk a few slices at a time. The Scan page shows the progress per block with
  the time left and has a Stop button (`POST /api/scan/jobs/{id}/stop`); the
  free disk space is checked before segmenting.
- CSV outputs: `pyshape-batch`, `pyshape-voxel`, the Batch page and the Scan page
  write the summary only by default; `--csv particles|both` (and the *CSV files*
  choice on the pages) add one CSV per particle (`--summary` means `both`).
  Every batch and scan run writes `pyshape_settings.txt` (units, method of the
  principal dimensions, cavities, convex hull, results selected, pySHAPE
  version, date; and the scan, segmentation and blocks for `pyshape-voxel`).
  The per-particle CSV also records `input_units`, `output_units`,
  `axes_method`, `cavities` and `pyshape_version`, and the principal dimensions
  `axis_S`, `axis_I`, `axis_L` are now default results (summary columns
  included). `pyshape-voxel` passes `--min-voxels` to the segmentation too, as
  the Scan page does.
- Form classes on the Zingg diagram (#38): each particle is flat, compact,
  bladed or elongated after Angelidakis et al. (2022; flatness or elongation
  above 0.2) by default, or Zingg (1935; S/I and I/L below 2/3) with
  `classification="zingg"` (`--classification` for `pyshape-batch` and
  `pyshape-voxel`, *Form classes* on the three pages, `classification` in the
  HTTP API). New `pyshape.form.form_class` and `FORM_CLASSIFICATIONS`,
  `AnalysisResult.form_class`. The per-particle CSV gains `form_classification`
  and `form_class` rows, the summary a `form_class [<scheme>]` column, and the
  scheme is recorded in `pyshape_settings.txt`. An unknown scheme is refused
  before any file is analysed.
- Charts (#38): the **Zingg** tab tints the regions of the chosen scheme, with a
  choice between the two schemes; the **Histograms** tab adds the cumulative
  curve of the selected result with D10, D50 and D90, by number or by volume,
  also in its table (in place of the median); each chart has a PNG button. The
  Single particle page has a **Zingg** panel with the particle on the diagram and
  its class in both schemes. Help texts name the classes Flat, Compact, Bladed
  and Elongated.
- `load_scan`, `segment_source` and `SegmentationCancelled` are exported from
  `pyshape` (#1), next to `segment_volume`; examples 06 and 07 use them from there.
- A grain cut by the edge of its block's margin is segmented again in a box of
  its own instead of the whole block being redone with a wider margin; the
  settings record `grains_repaired` and `widest_repair_margin` (in place of
  `blocks_redone` and `widest_margin`). The whole sand scan (42 GB, 4 processes)
  took 306 s instead of 406 s, where one block had been redone.
- Segmentation in parallel processes: blocks are segmented at once
  (`segment_source(..., workers=N)`, `segment_volume`, `pyshape-voxel
  --segment-workers N`, *Processes* on the Scan page; default 1). The split into
  blocks stays automatic: each process holds its own block, so the memory budget
  is shared and the blocks are smaller. The labels are the same as in one
  process with the same blocks. The plan (processes, blocks, extra work in the
  margins; `on_plan`) is printed by `pyshape-voxel`, shown with the progress of
  the Scan page and recorded in the settings (`parallel`), with a warning when
  the blocks are mostly margin. The README and the help of the Scan page say how
  to choose the processes and the memory. `pyshape-voxel --workers` still sets
  the processes of the grain analysis only.
- Scan page: when scikit-image, tifffile or SciPy is missing, the error names
  each missing package, the server's Python and the command that installs them.
- Grains analysed in parallel processes: `analyze_labels(..., workers=)`,
  `pyshape-voxel --workers` (default: all cores but one), and the Scan page;
  identical results, and the analysis falls back to one process if the workers
  cannot start.
- The Scan page's temporary files go to `.pyshape-temp` in the current folder,
  or to `pyshape-web --work-dir` (`PYSHAPE_WORK_DIR`), instead of the system's
  temporary folder.
- Distance map of the watershed (`segment.distance_map`) with the values of
  SciPy's and about a third of its temporary memory, and the watershed of
  scikit-image run on padded arrays built once (identical labels; the public
  function is used if its internals differ): the segmentation peak drops from
  about 56 to 28 bytes per voxel with the watershed (22 without), so blocks can
  be about twice as large for the same memory.
- `examples/assets/synthetic_scan/`: a synthetic 16-bit scan of known grains
  with its exact labels (`examples/make_synthetic_scan.py`).
- `AnalysisResult.source_details`: where a particle comes from (for grains:
  label, class, voxel size, meshing, voxel count, `voxels_across`, border and
  ignored-voxel flags), as CSV rows after `source_file` and as summary columns.
- Examples (#39): eight short, commented scripts in `examples/`, to read in
  order (`examples/README.md`): one particle, units and the principal-dimension
  methods, a folder and its summary, cavities and the convex hull, a labelled
  image, segmenting a scan, a whole scan in blocks, and the results in code
  (D10/D50/D90). They run on the committed data, and `tests/test_examples.py`
  runs them all.
- The same results layout on the three pages of the browser interface: a
  Results section with the download button in its heading, then tabs (Table and
  Zingg on the Single particle page, which showed them one after the other;
  Table, Histograms and Zingg on the Batch and Scan pages). The main buttons
  read "Analyse the particle", "Analyse all particles", "Analyse all grains".
- `Metric.unit_ascii` (#42): the unit in ASCII (`mm^3`, `mm^5`, `um`), as in
  the CSV files, for printing on any console. `Metric.unit` stays Unicode
  (`mm³`, `mm⁵`, `µm`); the CSV files keep ASCII units. README: printing
  `metric.unit` on Windows with the output redirected (cp1252, no `⁵`) needs
  UTF-8 mode (`python -X utf8`, `PYTHONUTF8=1`).
- Starting `pyshape-web` (#12): the interface opens in the browser once the
  server is ready (`--no-browser` to turn it off; not on Linux without a
  graphical session). Without `--port`, port 8000 is used, or the first free
  port after it; a port given with `--port` that is in use stops the start with
  a message. The start-up message gives the address, how to stop the server and
  the command that starts it again (`python -m pyshape.web` when `pyshape-web`
  is not on PATH).
  When a package of the `web` extra (fastapi, uvicorn, python-multipart) is
  missing, `pyshape-web` names it and the command that installs it into the
  Python that ran it, instead of a traceback.
- Portable Windows zip (#12): the official embeddable Python for Windows with
  pySHAPE and its `web`, `analysis`, `mesh` and `voxel` extras, and a
  `start.bat` that starts the browser interface; no installation, pip or
  internet needed. Built (`tools/portable/build.py`), smoke-tested (start,
  pages, one analysis, the Scan page's packages) and attached to each published
  release by `.github/workflows/portable.yml`.

### Development
- `zip.js` shared by the Batch and Scan pages; the tab bar of the results
  (`resultCharts.tabs` in `charts.js`) shared by all three pages.
- The noise rule (`min_region`) calls scikit-image with `max_size` from version
  0.26 on (`min_size`/`area_threshold` before). With scikit-image 0.26, even the
  old arguments removed specks and filled holes of exactly `min_region` voxels;
  they are kept again, as with earlier versions, and there are no deprecation
  warnings. On the dry sand scan this keeps 221 specks of exactly 50 voxels in
  the container wall that 0.26 had dropped.

## 0.2.2 (2026-11-30)

Features of the original SHAPE that were missing (checked against
github.com/vsangelidakis/SHAPE).

### New
- Principal dimensions from three more boxes: `axes="min_surface_area"` and
  `axes="min_sum_edges"` (oriented boxes of minimum surface area or minimum
  S + I + L, SHAPE's `minSurfaceArea` and `minSumEdges`; require SciPy) and
  `axes="aabb"` (box aligned with the coordinate axes, SHAPE's AABB; depends
  on the orientation of the particle). In the library, `pyshape-batch --axes`,
  the HTTP API and both interfaces. New `pyshape.minimal_box`,
  `min_surface_area_box`, `min_sum_edges_box`, `aabb_box`;
  `OrientedBox.surface_area` and `.sum_edges`.
- `bounding_sphere_diameter`: diameter of the minimal bounding sphere
  (SHAPE's `Minimal_bounding_sphere`), exact, with Welzl's algorithm, in the
  group "Size and mass properties" (not exported by default). Available for
  open meshes too. New `pyshape.min_bounding_sphere` / `Sphere`. Results now
  have 35 metrics.
- Convex hull analysed as a particle (SHAPE's `Convex_hull` particle type):
  `convex_hull=True` in `analyze_mesh`, `analyze_file`, `analyze_folder`,
  `pyshape-batch --convex-hull`, the HTTP API (field `convex_hull`) and a
  check box in both interfaces, whose previews then show the hull. Requires
  SciPy. The result records it (`convex_hull`), and CSV files gain the row
  `analysed,convex_hull`. New `pyshape.convex_hull_mesh`.

### Fixed
- Desktop preview: the coordinates are in the length unit of the results
  (named in the title) instead of metres; they follow the output units.

### Development
- `tools/audit.py`: reference cases for the new box methods and the convex
  hull.

## 0.2.1 (2026-11-27)

### New
- Mesh diagnosis and repair (#3). The analysis is unchanged and never repairs
  a mesh. For an open or non-manifold mesh, the result `warnings` (and so the
  CSV files, the batch summary and both interfaces) say whether the openings
  look like small gaps left by export or rounding (boundary vertices within a
  tolerance of another boundary vertex) or like holes. New
  `pyshape.diagnose_mesh` / `MeshDiagnosis`.
- `pyshape-repair` command and `pyshape.repair_mesh` / `RepairReport`: merge
  coincident vertices, remove degenerate and duplicate triangles, and stitch
  boundary vertices within a tolerance (default 1e-3 x the median edge
  length; only boundary vertices move, by at most the tolerance; no chaining;
  refused if it would create non-manifold edges). Holes are not filled. The
  repaired mesh is written to a new file with a JSON report (every step, the
  largest displacement, area before and after, pySHAPE version, SHA-256 of
  the input).
- `pyshape.write_stl`: binary STL when lossless, otherwise ASCII with 17
  significant digits.
- `examples/assets/synthetic/sphere_with_gaps.stl`: a sphere whose
  hemispheres do not share their seam vertices (gaps of 1e-6).

### Changed
- Convexity: the convex hull is built from coordinates relative to the vertex
  mean, so its precision no longer depends on how far the particle is from
  the coordinate origin (#32; about 2e-12 relative at 1e6 particle sizes
  before, round-off now). Values near the origin are unchanged.

### Documentation
- Where the boxes and ellipsoids of the principal dimensions are centred
  (#32): box centre, barycentre (inertia-equivalent ellipsoid) or fitted
  centre (fitted ellipsoid); never the coordinate origin. Docstrings, help
  texts and README. New tests check that every result is invariant under
  translation and that the centres move with the particle.

### Development
- `tools/audit.py`: reference cases for the open synthetic files
  (`open_ellipsoid`, `sphere_with_gaps`), including their warnings.

## 0.2.0 (2026-11-27)

### New
- Internal cavities (#2): `cavities="keep"` (library, `pyshape-batch
  --cavities`, HTTP API and both interfaces) treats nested closed shells by the
  even-odd rule, so a shell inside another is a cavity. Mass properties and
  `surface_area` refer to the material, form descriptors to the outer envelope.
  New results `surface_area_outer`, `n_cavities`, `cavity_volume` and
  `porosity` (the last three unavailable with the default `cavities="fill"`,
  which keeps the previous behaviour). New `pyshape.prepare_solid` /
  `PreparedSolid`; `prepare_mesh(..., cavities=...)`. Cavity walls are orange
  in the previews.
- `examples/assets/synthetic/`: a fixed collection of synthetic test
  particles (generated by `examples/make_synthetic_assets.py`), used by the
  tests and the audit.
- Preview (desktop and browser): each triangle is coloured by the side facing
  the viewer, light blue for the outer side and darker blue for the inner
  side (orange is kept for nested shells), so that
  the inside of the surface showing through openings or depth-sorting gaps is
  not mistaken for the outside. An opacity control (5 to 100 %, default 20 %)
  makes the surface transparent, so that cavity walls and the inner side show
  through. The X, Y, Z axes are veiled by the translucent surface where they
  are inside or behind the particle (browser: depth-sorted together with the
  triangles; desktop: drawn beneath the mesh). Display only; results are
  unchanged.
- Help texts (`pyshape.descriptors`, `/api/descriptors`) say what each result
  refers to when cavities are kept (material or outer surface), and cover the
  new results, the "Nested shells" control, the four principal-dimension
  methods, the preview colours and opacity, and the new result groups.

### Changed
- Browser preview: dragging is grab-and-turn (the surface under the pointer
  follows it).
- `tools/audit.py`: new reference cases for the synthetic files with cavities
  (`cavities="keep"`); PCA degeneracy is judged on the outer envelope, on
  which the PCA box is measured.
- Tests that need manifold3d (solid unions with `cavities="fill"`) are skipped
  without it, and unavailable values are compared without `pytest.approx`
  (newer pytest rejects `None`).

### Fixed
- Browser preview: the camera is right-handed; before, the particle was drawn
  as its mirror image.

## 0.1.4 (2026-11-27)

### New
- Principal dimensions from an equivalent ellipsoid (#6):
  `axes="inertia_ellipsoid"` (ellipsoid with the particle's volume and
  principal moments of inertia) and `axes="fitted_ellipsoid"` (area-weighted
  least-squares ellipsoid through the surface vertices, checked to be an
  ellipsoid), in the library, `pyshape-batch --axes`, the HTTP API and both
  interfaces. New module `pyshape.ellipsoid` (`inertia_ellipsoid`,
  `fitted_ellipsoid`, `fit_ellipsoid`, `Ellipsoid`). Defaults are unchanged.

- In-app help in the desktop viewer and on both browser pages: hovering over
  a result or a control shows a one-line description; the "?" buttons (and,
  in the browser, a click on a result's name) open the definition, formula,
  what it depends on and the references. The texts are in the new module
  `pyshape.descriptors`, keyed by metric key and control name, and are served
  by `GET /api/descriptors`. The table of metric keys in `/docs` gains a
  description column. Results are unchanged.
- The browser interface (single-particle and batch pages) and the HTTP API
  accept the formats of the library except the text glTF (`.gltf`): STL
  (native, no extra package) and OBJ, PLY, OFF, GLB, 3MF and DAE (read by
  trimesh), with any case of the extension. A `.glb` must embed its buffers
  and images; DAE also needs `pycollada`. Results for STL files are
  unchanged.

- Every result of a file records its reader: `reader` is `builtin-stl`,
  `trimesh` (formats other than STL) or `trimesh-fallback`, with
  `reader_version` (the trimesh version when trimesh was used) and `warnings`.
  They are in the JSON results and the HTTP API, in CSV files (rows `reader`,
  `reader_version`, `warning` after `source_file`), in the batch summary
  (columns `reader`, `warnings`) and in both interfaces.
- `strict_stl=True` (`load_geometry`, `analyze_file`, `analyze_folder`) and
  `pyshape-batch --strict-stl` read STL files only with the built-in parser.

### Changed
- trimesh 5.0 or later is required (extras `mesh`, `gui`, `web`): it refuses
  references of uploaded files to files outside their folder.
- STL files are always read by the built-in parser, also when trimesh is
  installed (before, trimesh read them whenever it was installed). If the
  parser rejects a file and trimesh is installed, trimesh is tried and the
  result carries a warning with the parser's reason. Results for well-formed
  STL files are unchanged: merged vertices are now kept in order of first
  appearance, as trimesh did. Without trimesh, the vertex order changes from
  sorted to first appearance, which can change the PCA box of shapes whose
  principal directions are not unique.
- The STL parser gives the exact reason for a rejected file (e.g. a triangle
  count that does not match the file size), reads ASCII files with 8-bit
  (e.g. Latin-1) names, and rejects NaN or infinite coordinates in binary files
  too.
- CSV exports of files have the new metadata rows, and the batch summary the
  new columns, described above.
- Results are grouped by what they depend on (#7): "Mesh", "Size and mass
  properties", "Form, surface-based (independent of the box)" (Wadell
  sphericity, convexity, surface orientation tensor), "Principal dimensions
  (<box>)" (S, I, L) and "Form from S, I, L (<box>)" (Krumbein sphericity,
  Zingg ratios, Potticary, Kong & Fonseca and Angelidakis indices). Keys,
  values and units are unchanged; the order of the metrics, and therefore of
  the CSV rows and batch-summary columns, follows the groups (convexity now
  comes after Wadell sphericity). The eigenvalues are labelled
  "Eigenvalue f1 (surface orientation tensor)" etc.
  `pyshape.analysis.result_groups(axes)` gives the group names in order.
- The desktop viewer labels the axes control "Principal dimensions (S, I, L)",
  as the browser interface does (it was "Principal axes").
- The flatness/elongation indices of Angelidakis et al. are cited as 2022
  (Powder Technology 396, 689-695; published online in 2021).

### Development
- `tools/audit.py` (see `docs/audit.md`): inventory of every function, class
  and method (location, exported, documented, tested, deprecated) and a check
  of the public interface, CLI options, HTTP routes and the results of
  reference meshes against a recorded baseline (`tools/baseline/`).
  `python tools/audit.py tests` runs the unit tests and the check;
  `tests/test_audit.py` runs the check in pytest and CI.
- `networkx` is part of the `dev` extra (validation meshes in the tests).

## 0.1.3 (2026-11-24)

### Changed
- Mesh preparation (`validate_mesh`, `prepare_mesh`: validation, orientation of
  closed shells, solid union) moved from `pyshape.analysis` to the new module
  `pyshape.preprocess`. The old imports still work (`from pyshape import
  prepare_mesh`, `pyshape.analysis.prepare_mesh`,
  `pyshape.analysis.validate_mesh`). No change in results.

## 0.1.2 (2026-11-24)

### New
- Batch analysis of a folder of particles: `analyze_folder()` in the Python
  module and the `pyshape-batch` command write one CSV file per particle, named
  after its input file, with an optional summary table (`pyshape_summary.csv`).
  Files that cannot be analysed are reported and skipped.
- Batch page in the browser interface (`/batch`), separate from the
  single-particle page: choose a folder (optionally with subfolders) or several
  files, follow the progress per file, and download the CSV files one by one or
  as a zip archive with an optional summary.
- `POST /api/analyze` accepts `include_csv=true` and then also returns the CSV
  text.
- Complete API documentation at `/docs`: overview with examples, the list of
  metric keys, descriptions and allowed values of every field, response
  schemas, CSV download and error responses.
- `prepare_mesh` is public (`from pyshape import prepare_mesh`) and documented:
  it returns the surface that is actually analysed, after orientation of the
  closed shells and solid union.
- Explicit units: every result carries its unit, and the new `output_units`
  option (library, HTTP API and both interfaces) gives dimensional results in
  m (default, as before), mm, µm, cm, inch or the input units.

### Breaking changes
- The surface-orientation-tensor elongation is renamed from `orientation_R`
  ("rodness") to `orientation_E`, as in Orosz et al. (2021); values are
  unchanged. Readers of CSV or JSON exports that use `orientation_R` must
  be updated.
- CSV exports have a third column, `unit`.
- `units="auto"` (size-based guess of the input units) has been removed and is
  rejected with a list of the valid units; the desktop interface now starts
  with `as-is`, as the browser interface does.

### Documentation
- Orosz, Angelidakis and Bagi (2021) cited for the indices of the surface
  orientation tensor.
- Sadegh Nadimi added as author; author affiliations updated.

## 0.1.1 (2026-11-06)

See the GitHub release: https://github.com/DeustoFoam/pySHAPE/releases/tag/v0.1.1

## 0.1.0

First release.
