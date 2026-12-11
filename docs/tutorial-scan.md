# Tutorial: the grains of a µCT scan, step by step

This tutorial takes the synthetic scan of
[`examples/assets/synthetic_scan/`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/assets/synthetic_scan/README.md) through
the **Scan (µCT)** page of `pyshape-web`, from the slices to the form classes of its
grains. The scan is small (110 × 90 × 80 voxels) and its answer is known: two light
spheres that touch, one heavy sphere, a dense inclusion ("oxide") to leave out, and a
container wall, all in noisy, blurred grey levels. Every value below is what the page
shows for this scan; the pictures are made by `tools/capture_screenshots.py tutorial`,
which drives the page the same way and prints these values.

You need pySHAPE with the `web` and `voxel` extras: the portable archive and the command of
[Installation](installation.md) include both. Then start the interface (portable archive:
`start.bat` or `./start.sh`):

```bash
pyshape-web            # starts the local server and opens the pages in the browser
```

Open the **Scan (µCT)** page. The settings are on the left, in the order of the steps;
the preview, the histogram of grey values and the results are on the right. How the
segmentation works, and its limits, is explained in [µCT scans](scans.md).

## 1. Load the scan

Under **1. Choose the scan**, click **Choose folder** and choose
`examples/assets/synthetic_scan/scan_slices` (80 TIFF slices, `slice_000.tif` …
`slice_079.tif`), then **Load the scan**. The slices are sent one by one to the local
server, which keeps them until the page is closed.

![Step 1: the folder of 80 TIFF slices chosen, and the Load the scan button](images/tutorial-scan-1-load.png)

The status line reports what was read:

> Greyscale scan: 110 × 90 × 80 voxels (x, y, z), uint16, 80 files. Set the classes,
> the region and the voxel size, then segment.

The preview shows the middle Z slice. In this tutorial it shows the X section at x = 40
instead (**Section**: X, position 40), which cuts through the middle of all four objects.

## 2. Give the voxel size

The voxel size is never read from the files (scanners and reconstruction programs can
disagree); what the files say is shown as a note under the fields. These TIFF slices
say nothing. Type **6.2** as the XY pixel size, leave the Z spacing empty (cubic voxels)
and choose **Micrometres**, the voxel size and unit of the sand scans this example
imitates.

![Step 2: XY pixel size 6.2, Z spacing equal to XY, in micrometres](images/tutorial-scan-2-voxel-size.png)

## 3. Say what a particle is

A grain is assigned to the class that contains the median grey value of its interior.
**Particle** classes are analysed, **ignore** classes are left out. After loading, the
page suggests a single class, `particle`, from 19 876.4 up.

First read the grey values on the image. Set **Click or drag on the image** to *only
reads values* and click on each material. The status line gives the grey values of the
7 × 7 square under the pointer:

| Clicked on | Grey values | Average | Standard deviation |
| --- | --- | --- | --- |
| a pore | 6 840 … 12 661 | 10 169 | 1 284 |
| a light grain | 22 292 … 29 720 | 25 226 | 1 364 |
| the heavy grain | 36 923 … 42 075 | 39 696 | 1 321 |
| the oxide | 57 209 … 63 530 | 60 325 | 1 436 |

In the default mode (*sets the class: min … max of the area*), the same click or a
dragged rectangle sets the range of the selected class instead. Here, define four classes
with **Add a class**, and type the ranges:

| Class | From | To | Role |
| --- | --- | --- | --- |
| light | 17 501 | 32 000 | particle |
| heavy | 32 001 | 50 000 | particle |
| oxide | 50 001 | (empty: max) | ignore |
| wall | 13 000 | 17 000 | ignore |

The light class starts half-way between the pores (about 10 000) and the light grains
(about 25 000), just above the container wall (15 000). It does not start at the
suggested 19 876: each grain's surface is placed half-way between the background and
its own grey level, but never below its class's lower bound, so a higher bound would
remove the outer voxel layer of the light grains. The wall lies at x ≥ 100, outside
this section; as an ignore class below the particle threshold, it marks the grains that
touch it.

![Step 3: the four classes on the left; the preview coloured by class and the histogram of grey values with the class ranges](images/tutorial-scan-3-classes.png)

The preview colours each voxel by its class, and the histogram shows the class ranges
over the grey values (logarithmic counts). Class edges can also be dragged on the
histogram. With the pointer on a light grain, the line under the preview reads
`x 40, y 30, z 52: grey value 24053 (light)`.

## 4. Segment

**4. Region** is the whole volume by default (110 × 90 × 80 voxels, 0.8 million). A
large scan can be segmented in parts by giving a smaller region here.

Under **5. Segmentation**, keep the filter σ of 1 voxel and set:

- **Noise: min. region** 27 voxels: specks and holes smaller than this are removed or
  filled;
- **Touching grains**: *Separate (watershed)*, with **Watershed h** 2 voxels (larger
  values split less);
- **Min. grain voxels** 50.

Then click **Segment**.

![Step 4: the segmentation settings: filter σ 1, min. region 27, watershed with h = 2, at least 50 voxels per grain](images/tutorial-scan-4-segment.png)

The status line reports the grains found and what was dropped:

> 3 grains in 0.17 s (regions 4, dropped ignored 1, light 2, heavy 1). Check them on the
> preview, then analyse.

Four regions were found, and the one whose interior is in the oxide range was dropped.
The two touching light spheres were separated, and the heavy sphere kept its own class.

## 5. Check the grains on the preview

With **Grains** ticked, each grain is filled with its own colour and outlined. Move the
pointer over the image: the line under the preview gives the grain number as well as
the grey value and class.

![Step 5: the X section at x = 40 with the three grains outlined, two touching light grains separated along their contact, the heavy grain on its own, and the oxide not outlined](images/tutorial-scan-5-check.png)

| Pointer on | Readout |
| --- | --- |
| upper light sphere | `x 40, y 30, z 25: grey value 24379 (light), grain 1` |
| lower light sphere | `x 40, y 30, z 52: grey value 24053 (light), grain 2` |
| heavy sphere | `x 40, y 65, z 55: grey value 37380 (heavy), grain 3` |
| oxide | `x 40, y 70, z 20: grey value 60949 (oxide)` (no grain) |

Browse other sections with the slider before going on. If two grains are merged,
lower h; if one grain is cut in two, raise it. If noise appears as grains, raise the
minimum region or the minimum grain size. Then segment again.

## 6. Choose the meshing

Each grain is meshed by marching cubes, scaled by the voxel size and analysed like any
particle. Under **6. Meshing**, choose **Grey values of the scan**: the surface follows
the scan's grey values at each grain's surface level. It is the most accurate meshing
for a scan segmented by pySHAPE (see the voxel-resolution study in
[µCT scans](scans.md)). Keep **Leave out grains cut by the region border** ticked.

![Step 6: meshing from the grey values of the scan, grains cut by the region border left out](images/tutorial-scan-6-meshing.png)

**Export the grain meshes (STL)** writes the meshes with the chosen meshing, if you want
to look at them in another program.

## 7. Analyse

Under **7. Analysis**, choose how the principal dimensions S, I, L are measured. Here it
is the **Minimum-volume box**. **8. Output** sets the units of the results and whether
they are saved in a working folder. Then click **Analyse all grains**. The status line
ends with `Finished: 3 grains analysed, 0 skipped, 0 failed.`, and the table lists the
grains:

![Step 7: the results table: three grains, their class, voxels across, volume in cubic micrometres, Wadell sphericity and convexity](images/tutorial-scan-7-analysis.png)

| Grain | Class | Voxels across | Volume (µm³) | Wadell sphericity | Convexity |
| --- | --- | --- | --- | --- | --- |
| grain_0001 | light | 29.86 | 3.292 × 10⁶ | 0.9928 | 0.9961 |
| grain_0002 | light | 27.72 | 2.637 × 10⁶ | 0.9902 | 0.9899 |
| grain_0003 | heavy | 25.86 | 2.116 × 10⁶ | 0.9983 | 0.9998 |

Each **CSV** link gives all the results of one grain. **Download all results (.zip)**
gives the CSV files chosen under **8. Output** (the summary, one CSV per grain, or both)
and `pyshape_settings.txt`.

The exact labels of the scan (`labels.npy`) give the reference. The spheres have radii
of 15, 14 and 13 voxels, so their equivalent diameters are 186.0, 173.2 and 161.0 µm
(from their voxel counts). The analysis gives 184.6, 171.4 and 159.3 µm: about 1 % less,
because the grey-level surface lies slightly inside the voxels of the labels in this
blurred, noisy scan. The sphericities are within 1 % of 1.

## 8. Look at the charts

The **Histograms** tab shows the distribution of any result, by class, with its
cumulative curve and D10, D50 and D90. For the **Equivalent diameter (sphere of equal
volume)**, the three grains fall in bins of 5 µm, and the cumulative curve gives D10
159.3 µm, D50 171.4 µm and D90 184.6 µm by number.

![Step 8: histogram and cumulative curve of the equivalent diameter, by class, with D10, D50 and D90 and a table of statistics per class](images/tutorial-scan-8-charts.png)

The **Zingg** tab places each grain in the form classes of Angelidakis et al. (2022) or
Zingg (1935). All three spheres here are **Compact** (two light, one heavy), as in the
picture of [µCT scans](scans.md). Each chart has a **PNG** button.

## The same without the browser

The command line does the segmentation and the analysis in one step (the results go to
`scan_slices_pyshape/`):

```bash
pyshape-voxel examples/assets/synthetic_scan/scan_slices --voxel-size 6.2 --units um \
    --class light:17501:32000 --class heavy:32001:50000 \
    --ignore oxide:50001:max --ignore wall:13000:17000 \
    --min-region 27 --h 2 --min-voxels 50 --meshing grey --summary
```

In Python, see [`examples/06_segment_a_scan.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/06_segment_a_scan.py), and
[`examples/07_whole_scan_in_blocks.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/07_whole_scan_in_blocks.py) for a
scan larger than the memory.
