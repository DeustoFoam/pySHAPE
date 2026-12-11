# Tutorial: particles in the browser, one file and a folder

This tutorial uses the **Single particle** and **Batch** pages of `pyshape-web` on the
synthetic particles of
[`examples/assets/synthetic/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples/assets/synthetic):
first one particle, its results, preview, Zingg diagram and CSV file; then the whole
folder, its table, histograms and Zingg diagram, and the zip of results. Every value
below is what the pages show for these files; the pictures are made by
`tools/capture_screenshots.py particles`, which drives the pages the same way and
prints these values. A scan of many grains has its own
[tutorial](tutorial-scan.md).

You need pySHAPE with the `web` extra, and the `analysis` extra (SciPy) for the
minimum-volume box and the geometric ellipsoid fit used below: the portable archive and the
command of [Installation](installation.md) include both. Then start the interface
(portable archive: `start.bat` or `./start.sh`):

```bash
pyshape-web            # starts the local server and opens the pages in the browser
```

The pages run on your computer: the files are sent to the local server only. Every
setting and result has a **?** next to it, or a name you can click, for its
description; the same texts are in [Result keys](result-keys.md).

## One particle: the Single particle page

### 1. Load the file

Under **Load geometry**, click **Choose file** and choose `rough_particle.stl`, an
irregular, non-convex particle of 5 120 triangles. STL files carry no unit: set
**Input units** to the unit of the coordinates in the file. This tutorial pretends that
the file is in **millimetres**.

![Step 1: rough_particle.stl chosen, input units in millimetres](images/tutorial-particles-1-load.png)

Other formats (OBJ, PLY, OFF, GLB, 3MF, DAE), tetrahedral meshes and point clouds are
read too; see [Input formats](formats.md).

### 2. Choose the settings

The settings are grouped in the order they are used:

- **Surface**: *Nested shells* says whether a shell inside another is a cavity (*keep*)
  or solid (*fill*, the default, as for the spheres of a clump). *More options* holds the
  smoothing of the mesh (Taubin passes, 0: none), the reduction of a dense mesh before
  the analysis, and the analysis of the convex hull instead of the particle. Leave them
  as they are.
- **Measurement**: *Principal dimensions* chooses how the short, intermediate and long
  dimensions S ≤ I ≤ L are measured: a box (PCA-aligned, of minimum volume, surface or
  edge sum, or aligned with the axes) or an equivalent ellipsoid. Choose **Fitted
  ellipsoid (geometric, always an ellipsoid)**. *Form classes* chooses the classes of the
  Zingg diagram; keep Angelidakis et al. (2022).
- **Output**: *Output units* **Millimetres**, and the suffix of the CSV file name
  (`_SHAPE`).

![Step 2: the Surface, Measurement and Output settings, with the geometric ellipsoid fit](images/tutorial-particles-2-settings.png)

How the methods for S, I, L differ, with pictures, is in the
[Descriptor guide](descriptors.md); which one to choose depends on what the results are
compared with (see [step 3](#3-analyse-and-read-the-results)).

### 3. Analyse and read the results

Click **Analyse the particle**. The status line reports

> Analysis complete. 3 parameters unavailable; see results.

and the line under **Results** records how they were computed:

> rough_particle.stl | Input: mm | Output: mm | Axes: geometric ellipsoid fit. Results in
> mm (area: mm², volume: mm³, inertia: mm⁵). Read by: built-in STL parser. Form class:
> elongated (Angelidakis et al. 2022).

![Step 3: the top of the results table, grouped by what the results depend on](images/tutorial-particles-3-results.png)

The table groups the results by what they depend on: the **Mesh** (2 562 vertices,
5 120 faces), **Size and mass properties** (surface area 15.2764 mm², volume
4.78955 mm³, centroid, principal moments of inertia, diameter of the minimal bounding
sphere), **Form, surface-based** (Wadell sphericity 0.899485, convexity 0.994055, and the
surface orientation tensor C 0.263083, F 0.359296, E 0.377621), then the **Principal
dimensions** of the chosen method and the **Form** indices computed from them:

| Result | Value |
| --- | --- |
| Short axis S (geometric ellipsoid) | 1.41312 mm |
| Intermediate axis I | 2.00307 mm |
| Long axis L | 3.25903 mm |
| Sphericity (Krumbein) | 0.643526 |
| Flatness, elongation (Angelidakis et al.) | 0.163131, 0.231957 |
| Zingg ratios S/I, I/L | 0.705477, 0.614621 |

The 3 unavailable results are the number of cavities, the cavity volume and the porosity:
they are computed only with *Nested shells: keep*. An unavailable result always says why
(here "cavities are filled with cavities='fill'"); it is never replaced by a number.

**The method for S, I, L matters.** The same steps on `cuboid_4_2_1.stl`, a box of
4 × 2 × 1 with 8 vertices, give:

| Principal dimensions | S | I | L | S/I | I/L |
| --- | --- | --- | --- | --- | --- |
| PCA-aligned box | 1 | 2 | 4 | 0.5 | 0.5 |
| Minimum-volume box | 1 | 2 | 4 | 0.5 | 0.5 |
| Fitted ellipsoid (geometric) | 1.33788 | 2.62975 | 5.03286 | 0.508749 | 0.522517 |
| Fitted ellipsoid (algebraic, as SHAPE) | unavailable | | | | |

The boxes give the edges of the box. The ellipsoid's axes are not enclosing dimensions:
they are longer than the edges here, while their ratios stay close to those of the box.
The algebraic fit needs at least nine vertices, so its 15 results that depend on S, I, L
are unavailable ("ellipsoid fit failed: an ellipsoid fit needs at least nine points with
positive weight"). Compare particles only with results from the same method.

### 4. Look at the particle

The **Geometry preview** shows the analysed surface: drag to turn it, scroll to zoom,
*Auto-rotate* and *Opacity* above it. The outside and the inside of the surface have
different colours, so an open mesh shows its inner side through the opening, and
cavity walls (with *keep*) a third colour.

![Step 4: the preview of rough_particle.stl with its axes](images/tutorial-particles-4-preview.png)

Large meshes are thinned for display only: here "Showing 4984 of 5120 faces"; the
results always use the full mesh.

### 5. The Zingg diagram

The **Zingg** tab places the particle by S/I (across) and I/L (up). The solid lines and
tinted regions are the form classes of Angelidakis et al. (2022), the dashed lines those
of Zingg (1935), whose limits are at 2/3:

![Step 5: rough_particle.stl on the Zingg diagram, in the elongated region](images/tutorial-particles-5-zingg.png)

> S/I 0.705, I/L 0.615: elongated by Angelidakis et al. (2022) (solid lines, tinted
> regions), elongated by Zingg (1935) (dashed lines).

**PNG** saves the diagram as an image.

### 6. Download the CSV file

The ticked results are exported. **Select none**, then tick the volume, the surface
area, the Wadell sphericity, S, I, L and the two Zingg ratios, and click **Download
selected CSV**. The file, `rough_particle_SHAPE.csv`, records the settings first, then
the results with their units:

```text
parameter,value,unit
source_file,rough_particle.stl,
reader,builtin-stl,
input_units,mm,
output_units,mm,
axes_method,geometric_ellipsoid,
cavities,fill,
pyshape_version,0.3.1,
form_classification,angelidakis,
form_class,elongated,
surface_area,15.276374670091261,mm^2
volume,4.789552385679438,mm^3
sphericity_wadell,0.8994846884004234,
axis_S,1.4131169681726452,mm
axis_I,2.00306501717349,mm
axis_L,3.259026309839953,mm
zingg_SI,0.7054773340141919,
zingg_IL,0.6146206954898313,
```

The CSV files keep every digit; the table rounds to six. Units in CSV files are written
in ASCII (`mm^3`). What each file contains is described in the
[Input and result contract](results.md).

## A folder: the Batch page

### 7. Choose the folder

Open the **Batch** page. Under **Choose particles**, click **Choose folder** and choose
`examples/assets/synthetic` (or choose single files with **Choose files**). The page
counts the mesh files:

> 14 mesh files to analyse; 1 other file ignored (subfolders are off).

The other file is the folder's README. These particles have no unit, so keep **Input
units** *As-is*: the results are then in the units of the files.

![Step 7: the folder of synthetic particles chosen: 14 mesh files to analyse](images/tutorial-particles-6-folder.png)

The other settings work as on the Single particle page and apply to every file. Four of
these particles are solids with cavities, so set *Nested shells* to **Inner shells are
cavities (keep)**; set *Principal dimensions* to **Minimum-volume box**, and *CSV files*
to **Both** (the summary, one row per particle, and one CSV per particle).

### 8. Analyse all particles

Click **Analyse all particles**. The files are analysed one after the other, each row of
the table showing its status, and the status line ends with

> Finished: 14 analysed, 0 failed. Download the zip, or single CSVs from the table.

![Step 8: the table of files, with two warnings for the open meshes](images/tutorial-particles-7-table.png)

Two rows carry a warning, with 11 results unavailable each, because their surfaces are
open and have no volume:

- `open_ellipsoid.stl`: "Open surface: 40 boundary edges. No boundary vertex lies within
  0.00022 (0.001 x the median edge length) of another: the openings are holes rather
  than export gaps"; pySHAPE does not fill holes.
- `sphere_with_gaps.stl`: "Open surface: 96 boundary edges. All 96 boundary vertices lie
  within 0.000144 (0.001 x the median edge length) of another boundary vertex: the
  openings are probably gaps left by export or rounding, which pyshape-repair can close".

What to do with them is explained in [Open meshes](open-meshes.md). A file that cannot
be read at all is marked *failed* and the others go on. The **CSV** column downloads
the CSV of one particle.

### 9. Histograms and cumulative curves

The **Histograms** tab draws the distribution of any result over the particles. Choose
*Result* **Sphericity (Wadell)**:

![Step 9: histogram and cumulative curve of the Wadell sphericity, with D10, D50 and D90](images/tutorial-particles-8-histogram.png)

> 4 bins of 0.1; 2 particles without this result left out.

The two open meshes have no volume, hence no Wadell sphericity. The cumulative curve
gives the share of the particles below each value, *by number* or *by volume* (as a sieve
analysis), with D10, D50 and D90:

| n | Mean | SD | Min | D10 | D50 | D90 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 12 | 0.8544 | 0.1385 | 0.6174 | 0.655 | 0.8741 | 0.9992 | 0.9998 |

The lowest value, 0.6174, is the torus; the highest are the spheres.

### 10. The Zingg diagram of the folder

The **Zingg** tab places every particle, with the number in each class. *Form classes*
switches between the classifications without analysing again (the CSV files keep the
one chosen before the analysis):

![Step 10: the 14 particles on the Zingg diagram, with the number of particles per class](images/tutorial-particles-9-zingg.png)

| Form class | Number | Share | Particles |
| --- | --- | --- | --- |
| Flat | 2 | 14 % | `ellipsoid_3_2_1`, `torus_3_1` |
| Compact | 10 | 71 % | the spheres, cubes and tetrahedron, `two_spheres_overlapping`, `open_ellipsoid` |
| Bladed | 1 | 7 % | `cuboid_4_2_1` |
| Elongated | 1 | 7 % | `rough_particle` |

Most compact particles lie on top of each other in the corner at S/I = I/L = 1: the
cubes and the regular tetrahedron exactly, the spheres within 0.001. Hover over a point,
or focus the chart and use the arrow keys, for the particle, its ratios and its class.
The open meshes appear here, since their box needs no volume. With the minimum-volume
box, `rough_particle` is at S/I 0.737, I/L 0.590 (with the geometric ellipsoid of step 3,
0.705, 0.615).

### 11. Download all results

**Download all results (.zip)** next to *Results* saves `synthetic_results.zip`, which
holds one CSV per particle (`cube_subdivided.csv`, …, named after the mesh files),
`pyshape_summary.csv` (one row per particle; its last columns are the form class, the
reader and the warnings), and `pyshape_settings.txt`, which records how the results were
computed:

```text
Analysis
  input units: as-is
  output units: as-is
  principal dimensions (S, I, L): min_volume
  pores (cavities): keep
  convex hull analysed instead: no
  smoothing of the mesh: none
  reduction of the mesh: none
  form classes (Zingg diagram): angelidakis: Angelidakis et al. (2022): flatness and elongation (Eq. 5) above 0.2
  results in the CSV files: standard selection
```

## The same without the browser

The command `pyshape-batch` writes the same files into the folder (here a copy of the
synthetic particles in `particles/`):

```bash
pyshape-batch particles --cavities keep --axes min_volume --csv both
```

and so does Python:

```python
from pyshape import analyze_folder

batch = analyze_folder("particles/", cavities="keep", axes="min_volume", summary=True)
print(batch.summary_path)  # particles/pyshape_summary.csv
for item in batch.items:
    print(item.path.name, item.result.form_class, item.result.values["zingg_SI"])
```

The options are listed in [Command-line tools](cli.md) and the functions in
[Analysing particles](analysis.md).
