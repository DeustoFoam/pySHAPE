# From CT to pySHAPE: scans and labelled images

pySHAPE analyses the grains of a 3D image, either a **greyscale µCT scan**,
which it segments with a deliberately simple method, or a **labelled image**
(one integer per grain, 0 for the background) made by a segmentation program.
Each grain is cropped, meshed by marching cubes of its voxels, scaled by the
voxel size and analysed like any particle, in memory; STL files are written
only on request. Install the `voxel` extra (scikit-image, tifffile).

Formats: a folder of TIFF slices (in the natural order of the file names), a
multi-page TIFF file, or a `.npy` file. Only the slices of the chosen region
are read, so large scans can be processed in parts.

The **Scan (µCT)** page of `pyshape-web` does all of this in the browser: the scan is
previewed in sections (true to scale), the particle classes are chosen on the image or on
the histogram of grey values, the segmentation is checked on the preview with the grain
outlines, and then every grain is analysed. The picture shows the synthetic scan of
`examples/assets/synthetic_scan/` after segmentation: three grains found, the dense
inclusion and the container wall left out.

![The Scan page after segmenting the synthetic scan: preview with a grain outlined and the classes overlaid, next to the first steps of the settings (scan, voxel size, grey-level classes)](images/web-scan.png)

After the analysis, the results are a table and two charts: histograms and the Zingg
diagram of the form classes.

![The Zingg diagram of the three grains, with the number of grains per form class](images/web-scan-charts.png)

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

<!-- snippet: skip (needs a scan in scan_slices/) -->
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
segment, check the grain outlines on the sections, choose the meshing, and
analyse. The steps are numbered on the page: 1 scan, 2 voxel size, 3 classes,
4 region, 5 segmentation (memory and processes under **Performance**),
6 meshing (with the export of the meshes), 7 analysis, 8 output. The histogram
of grey values covers the whole range of the scan (one bin per grey value for an
8-bit scan); 8- and 16-bit, signed 16-bit and 32-bit float scans are read as
they are. Next to the table of grains, the **Histograms** and **Zingg** tabs
chart the results as on the Batch page, by grain class. The CSV of
each grain, the summary and, if asked, each grain's mesh (STL) are written to a
working folder, by default `pySHAPE` inside the scan folder (Edge and Chrome can
write to a folder; other browsers download them as a zip). **Export the grain
meshes (STL)** writes the meshes right after the segmentation, without analysing
them, with the chosen meshing (`export_meshes(..., meshing=)`). Both write `pyshape_settings.txt`, which records the scan, region, voxel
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
| `meshing="blur"` (`--meshing blur`, Scan page) | Blurs the label mask by a Gaussian of `blur_sigma` (0.7) voxels before meshing it. |
| `smoothing=N` (`--smoothing N`, **More options** on every page) | N passes of Taubin smoothing of the mesh before the analysis; also for any mesh (`analyze_file`, `pyshape-batch`). Exported STL files are not smoothed. |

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

**Which meshing to choose.** From the study above:

- **A scan segmented by pySHAPE** (Scan page, `pyshape-voxel --class`): use
  `meshing="grey"`. It is the most accurate option, and reliable from about 20
  voxels across.
- **A labelled image without its scan**, or STL files built from voxel faces:
  use the mask with Taubin smoothing (`smoothing=20`, `--smoothing 20`),
  reliable from about 30 voxels across.
- **The segmented grain exactly as labelled**, e.g. to compare with another
  program that meshes the labels: keep the default `mask`. Its surface area is
  about 9 % too large at every resolution, and C, F and E can be off by up to 0.2.
- `blur` is kept for comparison only: it shrinks small grains.

The meshing and the smoothing are recorded in each result, the CSV files and
`pyshape_settings.txt`, so that results computed with different options are
never mixed up unnoticed.

On the Scan page, **Export the grain meshes (STL)** writes the meshes with the
meshing chosen in step 6 (Meshing), as **Keep each grain's mesh (STL)**
does; neither applies the smoothing, which is used only in the analysis. The
Single particle and Batch pages have the smoothing field too, for meshes made
from voxels elsewhere.

Examples: [05_labelled_image.py](../examples/05_labelled_image.py) (labelled image),
[06_segment_a_scan.py](../examples/06_segment_a_scan.py) (greyscale scan) and
[07_whole_scan_in_blocks.py](../examples/07_whole_scan_in_blocks.py) (blocks, labels
on disk, parallel analysis), all on the synthetic scan.
