# Development: examples, tests and releases

## Examples

[`examples/README.md`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/README.md) lists eight short scripts that each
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
with small gaps along a seam), and four solids with cavities, plus two `.xyz` point
clouds (a sphere and a rough cube). `python examples/make_synthetic_assets.py` regenerates them; their
[README](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/assets/synthetic/README.md) says what each is for.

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
the preview colours, HTTP responses, CSV output and its layout, batch analysis, bundled web
assets and the numbered examples (each run as a script).
`tests/test_charts_js.py` runs the chart code (D10/D50/D90 on known
distributions, form classes) in headless Chrome, Chromium or Edge. Tests that
need an optional extra (SciPy, manifold3d, FastAPI, scikit-image) or a browser
are skipped without it. `tests/test_doc_snippets.py` runs the Python examples of the
README and of `docs/` (each page's examples in order, in a folder holding a
`particle.stl` and a `particles/` folder); an example that cannot run there, e.g.
because it needs a scan, is preceded by `<!-- snippet: skip (reason) -->`. CI runs
the suite and builds the distribution, then checks that the installed wheel imports
and analyses without UI dependencies.

### Checking that existing behaviour is preserved

There is no separate baseline: changes to existing behaviour are caught by the
tests and by the generated reference pages.

- **Results**: the tests assert values against exact answers, SHAPE
  (`tests/test_shape_parity.py`) or reference values.
- **Signatures, defaults, exports, command-line options and HTTP routes**: they
  are written into [python-api.md](python-api.md), [cli.md](cli.md) and
  [http-endpoints.md](http-endpoints.md) by `tools/make_reference.py`, and CI fails
  if a page is not current. A changed signature therefore shows up as a diff of
  these pages in the pull request. `tests/test_exports.py` checks the exported
  names.
- **CSV layout**: `tests/test_csv_layout.py` pins the rows of a file's CSV and the
  header of the batch summary.

A change to any of these that is intended needs a CHANGELOG entry. Deprecate
before removing: keep the old name or parameter working, make it emit
`warnings.warn(..., DeprecationWarning, stacklevel=2)`, and say so in its
docstring and in the CHANGELOG ("Deprecated").

## Building and publishing

The package version is defined once, in `pyshape/__init__.py` (`__version__`). To build wheel and source archives:

```bash
python -m pip install ".[dev]"
python -m build
```

The resulting archives are in `dist/`; the HTML/JS/CSS assets and GPL licence
are included. Install a wheel in a fresh environment to validate a release.
On PyPI the distribution is `pyshape-particles` (`pyshape` is another project); the import
name is `pyshape`.

To release:

1. Change `__version__`, the version and date in `CITATION.cff`, the version in
   `.zenodo.json`, the release named by the install commands of `README.md` and `docs/`
   (`tests/test_docs.py` checks that they agree) and the changelog; run the tests.
2. Merge, then publish a GitHub release tagged `vX.Y.Z`.

Publishing the release runs `.github/workflows/publish.yml`, which builds the packages,
checks that the tag matches the version and uploads them to
[PyPI](https://pypi.org/project/pyshape-particles/) by trusted publishing (environment
`pyshape`; no token is stored). A version on PyPI cannot be uploaded again.
Anyone distributing pySHAPE must preserve its GPL licensing and its attribution to SHAPE.

## Where a change goes

The code is described in [architecture.md](architecture.md). A change usually touches the
places below; the tests named fail when one is forgotten.

| To add | Change | Checked by |
| --- | --- | --- |
| A result key | compute it in `compute_metrics` (`pyshape/analysis.py`); add its help text to `METRICS` in `pyshape/descriptors.py`; run `python tools/make_reference.py` | `tests/test_descriptors.py` (every key has help), `tests/test_docs.py` (the generated page is current) |
| A method for the principal dimensions (`axes`) | the function in `pyshape/bounding.py` or `pyshape/ellipsoid.py`; the method's name in `AXES_METHODS` and the labels in `pyshape/analysis.py`; its text in `AXES_METHODS` of `pyshape/descriptors.py`; the command-line choices follow from the labels | `tests/test_bounding.py`, `tests/test_ellipsoid.py`, `tests/test_descriptors.py` |
| An input format | the extension in `pyshape/io.py` (`SUPPORTED_EXTENSIONS`) and a reader in `pyshape/io.py` or `pyshape/readers.py`; the browser accepts it through `WEB_EXTENSIONS` in `pyshape/web.py`; the `file` text in `CONTROLS` of `pyshape/descriptors.py` and [formats.md](formats.md) | `tests/test_io.py`, `tests/test_readers.py`, `tests/test_web_formats.py` |
| A command-line option | `add_argument` in the tool's `main`; run `python tools/make_reference.py` | `tests/test_docs.py` (every option is in [cli.md](cli.md)) |
| An HTTP endpoint | the route in `pyshape/web.py` or `pyshape/web_scan.py`, with a `summary`; run `python tools/make_reference.py` | `tests/test_docs.py` (every endpoint is in [http-endpoints.md](http-endpoints.md)) |
| A control or chart of the browser interface | `pyshape/static/` (`app.js`, `batch.js`, `scan.js`, `charts.js`); its help text in `CONTROLS` of `pyshape/descriptors.py`; if the pages look different, rerun `python tools/capture_screenshots.py` (Playwright; `tutorial` also prints the values quoted in [the scan tutorial](tutorial-scan.md)) | `tests/test_web.py`, `tests/test_charts_js.py`, `tests/test_descriptors.py` |
| A public function | export it in `pyshape/__init__.py` (`__all__`) and give it a docstring; run `python tools/make_reference.py` | `tests/test_docs.py` (every public name is in [python-api.md](python-api.md) and has a description), `tests/test_exports.py` |

Result keys, command-line options and API names are a public interface: renaming or removing
one is a breaking change and belongs in the [changelog](changelog.md).

## Regenerating the reference pages

Four pages are generated from the code and must not be edited by hand:
[result-keys.md](result-keys.md), [python-api.md](python-api.md), [cli.md](cli.md) and
[http-endpoints.md](http-endpoints.md). After a change to a key, a signature, an option or a
route, run, with the `web` extra installed:

```bash
python tools/make_reference.py
```

The tests check that `result-keys.md` is current and that no public name, option or
endpoint is missing from the others. CI's "docs" job, on Python 3.12, checks every page
byte by byte (argparse and signatures print slightly differently on other versions), so
generate the pages with Python 3.12, or copy them from the job's diff:

```bash
python tools/make_reference.py --check --exact
```

## Pull requests

[CONTRIBUTING.md](https://github.com/DeustoFoam/pySHAPE/blob/main/CONTRIBUTING.md) sums up what a pull request needs; the pull-request
template lists it as checkboxes: docs updated, reference pages regenerated, a changelog
entry.
## Figures of the descriptor guide

The figures of the [descriptor guide](descriptors.md) are drawn from synthetic particles by
`tools/make_figures.py`, which also prints every number the guide quotes. After a change to
a descriptor, an axes method or the meshing of voxels, run it (it needs matplotlib, and the
`analysis` and `voxel` extras) and update the numbers in the guide:

```bash
python -m pip install matplotlib
python tools/make_figures.py
```

The pictures of the [examples gallery](examples.md) are made the same way by
`tools/make_gallery.py`, from the data in `examples/assets/` (matplotlib, and the
`analysis` and `voxel` extras). Run it again after regenerating that data or changing
what an example shows, and update the output quoted in the gallery:

```bash
python tools/make_gallery.py      # writes docs/images/gallery-*.png
```

## The documentation site

`docs/` is published at <https://deustofoam.github.io/pySHAPE/> with
[MkDocs Material](https://squidfunk.github.io/mkdocs-material/) (`mkdocs.yml`, the page
order in its `nav`). To see it while writing:

```bash
python -m pip install -r requirements-docs.txt
mkdocs serve          # http://127.0.0.1:8000/pySHAPE/, rebuilt on every change
```

A relative link must stay inside `docs/` (checked by `tests/test_docs.py`); link a file
elsewhere in the repository by its GitHub URL. A new page goes into the `nav` of
`mkdocs.yml` and the table of `docs/README.md`, the home page of the site. The workflow
`.github/workflows/docs.yml` builds the site for every pull request in strict mode (a
broken link, anchor or image fails it) and deploys it with
[mike](https://github.com/jimporter/mike), one version per release, on the `gh-pages`
branch: `main` as **dev**; a tag `vX.Y.Z` as **X.Y**, which becomes **latest**, the
version the site opens on. A version can also be deployed by hand (Actions > Docs > Run
workflow), e.g. a release whose tag predates the site.

