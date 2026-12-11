# Tutorial: grains of a labelled image in Python

<!-- snippets need: skimage, tifffile -->

A segmentation program (spam, 3D Slicer, Fiji with MorphoLibJ, Avizo, ...) gives a
**labelled image**: one integer per voxel, 0 for the background and 1, 2, 3, ... for the
grains. This tutorial analyses such an image in Python, checks the results against grains
of known size, and then segments a greyscale scan of the same grains in code. The
[scan tutorial](tutorial-scan.md) does the second part on the Scan page of the browser.

The data is the synthetic scan of
[`examples/assets/synthetic_scan/`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/assets/synthetic_scan/README.md),
copied to a folder `scan/` next to where the code runs:

- `scan/labels.npy`: the exact labels of four spheres, in an image of 80 × 90 × 110
  voxels (z, y, x);
- `scan/scan_slices/`: the greyscale scan of the same spheres, 80 TIFF slices, with noise
  and blur, a container wall, and a dense inclusion to leave out.

| Label | Grain | Radius (voxels) | Voxels |
| --- | --- | --- | --- |
| 1 | light sphere | 15 | 14 147 |
| 2 | light sphere, touching 1 | 14 | 11 422 |
| 3 | heavy sphere | 13 | 9 171 |
| 4 | dense inclusion ("oxide") | 9 | 3 071 |

Every block below runs as it is, in this order, and prints the values shown. You need
pySHAPE with the `voxel` extra (scikit-image, tifffile, SciPy), which the command of
[Installation](installation.md) includes.

## A labelled image

### 1. Read the image and give the voxel size

```python
import numpy as np
import pyshape

VOXEL_SIZE = 6.2  # µm

image = pyshape.load_labels("scan/labels.npy", voxel_size=VOXEL_SIZE)
print(image.labels.shape, image.labels.dtype, "labels", np.unique(image.labels)[1:])
print("voxel size:", image.voxel_size, "| notes:", image.notes)
```

```text
(80, 90, 110) uint8 labels [1 2 3 4]
voxel size: (6.2, 6.2, 6.2) | notes: []
```

The image is indexed (z, y, x). `load_labels` reads a `.npy` file, a TIFF file (one or
more pages) or a folder of TIFF slices, and rejects a greyscale scan given by mistake.
The voxel size is always given by you, in the input units: one value for cubic voxels or
`(dx, dy, dz)`. It is never read from the files, because scanners and reconstruction
programs can disagree; what a TIFF file says is put in `image.notes`, for information.
`crop=(z, y, x)` slices read only part of the image (step 4).

### 2. Analyse the grains

```python
grains = pyshape.analyze_labels(image, units="um", output_units="um")

for grain in grains:
    print(f"grain {grain.label}: {grain.n_voxels} voxels, {grain.voxels_across:.1f} across,"
          f" border: {grain.touches_border}, parts: {grain.n_parts}")
print(grains[0].result.warnings)
```

```text
grain 1: 14147 voxels, 30.0 across, border: False, parts: 1
grain 2: 11422 voxels, 27.9 across, border: False, parts: 1
grain 3: 9171 voxels, 26.0 across, border: False, parts: 1
grain 4: 3071 voxels, 18.0 across, border: False, parts: 1
['only 30.0 voxels across (equivalent diameter), fewer than 50: with this meshing the volume may be off by more than 2 % and S, I, L by more than 5 % (validation study, issue #43)']
```

Each grain is cropped, meshed by marching cubes of its voxels, scaled by the voxel size
and analysed like any particle, in memory. `analyze_labels` returns one `GrainResult` per
label: its voxel count, `voxels_across` (the diameter of the sphere of equal voxel
volume, in voxels), whether it touches the border of the image, its number of separate
parts (more than one usually means a segmentation problem), and `result`, the same
`AnalysisResult` as for a mesh file (see [Analysing particles](analysis.md)).
`units`, `output_units`, `axes`, `cavities`, `convex_hull` and `classification` work as
for one particle; `min_voxels` skips small grains, `label_ids` analyses only some labels,
and `workers=N` uses N processes.

The warning says that these grains are small for the default meshing: the validation
study found reliable volumes and dimensions from about 50 voxels across with it (step 5).

### 3. Compare with the exact volumes

The grains are spheres of known radius, so their exact volumes are known:

```python
RADII = {1: 15, 2: 14, 3: 13, 4: 9}  # voxels

print(f"{'label':>5s} {'volume [µm³]':>13s} {'exact':>10s} {'error':>6s}"
      f" {'S [µm]':>7s} {'L [µm]':>7s} {'2r [µm]':>8s} {'Wadell':>7s}")
for grain in grains:
    v = grain.result.values
    radius = RADII[grain.label] * VOXEL_SIZE
    exact = 4 / 3 * np.pi * radius**3
    print(f"{grain.label:5d} {v['volume']:13.4g} {exact:10.4g} {v['volume'] / exact - 1:+6.1%}"
          f" {v['axis_S']:7.1f} {v['axis_L']:7.1f} {2 * radius:8.1f} {v['sphericity_wadell']:7.3f}")
```

```text
label  volume [µm³]      exact  error  S [µm]  L [µm]  2r [µm]  Wadell
    1     3.364e+06  3.369e+06  -0.1%   190.1   192.2    186.0   0.917
    2     2.715e+06  2.739e+06  -0.9%   167.4   179.8    173.6   0.926
    3     2.179e+06  2.193e+06  -0.6%   163.3   167.4    161.2   0.919
    4     7.272e+05  7.278e+05  -0.1%   116.5   117.8    111.6   0.920
```

The volumes are within 1 % of the exact ones. S and L, the shortest and longest edges of
the PCA box (the default `axes`), are within 6 % of the diameter 2r: the box of a sphere
of voxels depends on how its terraces lie. The Wadell
sphericity of these spheres is about 0.92, not 1: a surface made of voxels is terraced,
so its area is too large at any resolution. Step 5 shows how to reduce that.

### 4. Grains at the border of the image

A grain that touches the border of the image may be cut by it. Read only the first 35
slices, which cut grain 1 and hold grain 4 whole:

```python
part = pyshape.load_labels("scan/labels.npy", voxel_size=VOXEL_SIZE,
                           crop=(slice(0, 35), slice(None), slice(None)))
cut = pyshape.analyze_labels(part, units="um", output_units="um")
for grain in cut:
    print(f"grain {grain.label}: {grain.n_voxels} voxels, border: {grain.touches_border}")
print(cut[0].result.warnings[0])

for grain in pyshape.analyze_labels(part, units="um", output_units="um", exclude_border=True):
    print(grain.label, "analysed" if grain.ok else f"skipped: {grain.skipped}")
```

```text
grain 1: 12885 voxels, border: True
grain 4: 3071 voxels, border: False
the grain touches the image border and may be truncated
1 skipped: touches the image border (may be truncated)
4 analysed
```

A cut grain is analysed with a warning; `exclude_border=True` skips it, and the grain
records why (`grain.skipped`; `grain.error` holds the reason of a grain that failed).
In a scan, grains at the edge of the field of view or of the chosen region are cut; leave
them out of size distributions.

### 5. Meshing and smoothing

By default (`meshing="mask"`) each grain is meshed exactly as labelled, which is
terraced. Two options reduce the terracing of a labelled image: `meshing="blur"` blurs
the label mask before meshing it, and `smoothing=N` applies N passes of Taubin smoothing
to the mesh before the analysis.

```python
options = {"mask": {}, "blur": {"meshing": "blur"}, "mask + smoothing 20": {"smoothing": 20}}
for name, option in options.items():
    results = pyshape.analyze_labels(image, units="um", output_units="um", **option)
    errors = [r.result.values["volume"] / (4 / 3 * np.pi * (RADII[r.label] * VOXEL_SIZE) ** 3)
              - 1 for r in results]
    wadell = [r.result.values["sphericity_wadell"] for r in results]
    print(f"{name:20s} volume error {min(errors):+.1%} to {max(errors):+.1%},"
          f" Wadell {min(wadell):.3f} to {max(wadell):.3f}")
```

```text
mask                 volume error -0.9% to -0.1%, Wadell 0.917 to 0.926
blur                 volume error -1.8% to -0.8%, Wadell 0.986 to 0.988
mask + smoothing 20  volume error -0.5% to +0.8%, Wadell 0.990 to 0.994
```

Smoothing brings the Wadell sphericity of the spheres close to 1 and keeps the volumes;
blurring shrinks the small grains. For a labelled image without its scan, use the mask
with `smoothing=20`, reliable from about 30 voxels across (the warning of step 2 still
gives the limit of the plain mask, 50); keep the plain mask to analyse the grains exactly
as labelled, e.g. to compare with another program. A greyscale scan segmented by
pySHAPE has a better option, `meshing="grey"` (step 9). The meshing and the smoothing
are recorded in each result (`result.source_details["meshing"]`, `result.smoothing`) and
its CSV. The measured errors at each resolution are in
[Validation](validation.md#meshing-voxels); the choice is explained in
[Choosing the settings](settings.md#terraced-meshes-smoothing) and
[µCT scans](scans.md).

### 6. Export the grains as STL files, and a table

`stl_dir` writes each grain's mesh as `grain_0001.stl`, `grain_0002.stl`, ... while the
grains are analysed (`prefix=` changes the start of the names). The files hold the
meshes as meshed, before any smoothing, in the input units (here µm):

```python
import csv
from pathlib import Path

grains = pyshape.analyze_labels(image, units="um", output_units="um", smoothing=20,
                                stl_dir="grains", min_voxels=100)
print(sorted(path.name for path in Path("grains").glob("*.stl")))

again = pyshape.analyze_file(grains[0].stl_path, units="um", output_units="um")
print(f"grain 1 read back: volume {again.values['volume']:.4g} µm³")

with open("grains.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["label", "voxels", "volume [um^3]", "sphericity_wadell", "form_class"])
    for grain in grains:
        writer.writerow([grain.label, grain.n_voxels, grain.result.values["volume"],
                         grain.result.values["sphericity_wadell"], grain.result.form_class])
```

```text
['grain_0001.stl', 'grain_0002.stl', 'grain_0003.stl', 'grain_0004.stl']
grain 1 read back: volume 3.364e+06 µm³
```

The STL read back has the volume of the unsmoothed mask (step 3), not that of the
smoothed analysis. `keep_meshes=True` keeps each mesh in memory, in
`grain.nodes` and `grain.faces`; `pyshape.mesh_label(mask, voxel_size)` meshes one
boolean mask. `grain.result.write_csv(path)` writes one grain's full CSV.

The same analysis from the command line writes the summary table and the STL files in
`scan/labels_pyshape/`:

```bash
pyshape-voxel scan/labels.npy --voxel-size 6.2 --units um --output-units um \
    --smoothing 20 --min-voxels 100 --summary --export-stl
```

## A greyscale scan

When the scan is not segmented yet, pySHAPE can segment it with a deliberately simple
method: grey-level classes, a watershed to split touching grains, and each grain's class
from its median grey value. How it works, and its limits, is in
[µCT scans](scans.md); this part is the code of
[`examples/06_segment_a_scan.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/06_segment_a_scan.py),
briefly.

### 7. Read the scan and segment it

```python
volume = pyshape.load_scan("scan/scan_slices")
print(volume.shape, volume.dtype, "grey", volume.min(), "to", volume.max())

classes = [
    pyshape.GreyClass("light", 17501, 32000),
    pyshape.GreyClass("heavy", 32001, 50000),
    pyshape.GreyClass("oxide", 50001, 65535, role="ignore"),
    pyshape.GreyClass("wall", 13000, 17000, role="ignore"),
]
segmentation = pyshape.segment_volume(
    volume, classes, voxel_size=VOXEL_SIZE, smooth_sigma=1.0, min_region=27,
    split="watershed", h=2, min_voxels=50)
print(segmentation.counts)
print(segmentation.label_classes)
```

```text
(80, 90, 110) uint16 grey 2980 to 65163
{'regions': 4, 'dropped_small': 0, 'dropped_ignored': 1, 'dropped_unclassified': 0, 'light': 2, 'heavy': 1}
{1: 'light', 2: 'light', 3: 'heavy'}
```

The classes are read off a histogram of the grey values (the Scan page draws it). The
**particle** classes are analysed; the **ignore** classes are left out (the oxide) or
mark voxels that grains may touch (the wall). The lowest particle class starts just above
the wall, half-way between the pores (about 10 000) and the light grains (25 000).
`smooth_sigma` is the Gaussian filter against noise, `min_region` the size of the specks
removed and holes filled, `h` the depth of the watershed (larger splits less), and
`min_voxels` the smallest grain kept. Three grains are found: the two touching light
spheres are split, and the oxide is dropped.

### 8. Check the segmentation

Here the exact labels are known, so each grain found can be compared with the grain it
overlaps most:

```python
exact = image.labels
for label, name in segmentation.label_classes.items():
    found = segmentation.labels == label
    match = np.bincount(exact[found]).argmax()
    truth = exact == match
    print(f"grain {label} ({name}): exact grain {match},"
          f" overlap {(found & truth).sum() / (found | truth).sum():.3f}")
```

```text
grain 1 (light): exact grain 1, overlap 0.975
grain 2 (light): exact grain 2, overlap 0.975
grain 3 (heavy): exact grain 3, overlap 0.988
```

With a real scan, check the grain outlines on sections of the scan instead, as the Scan
page does.

### 9. Analyse the grains, meshed from the grey values

Passing the segmentation (not only its labels) adds each grain's class to its results.
`meshing="grey"` meshes the grey values of the scan at each grain's surface level, so the
scan is passed too:

```python
grains = pyshape.analyze_labels(segmentation, VOXEL_SIZE, units="um", output_units="um",
                                meshing="grey", scan=volume)
for grain in grains:
    v = grain.result.values
    print(f"grain {grain.label} ({grain.result.source_details['class']}):"
          f" volume {v['volume']:.4g} µm³, Wadell {v['sphericity_wadell']:.3f},"
          f" warnings: {len(grain.result.warnings)}")
```

```text
grain 1 (light): volume 3.292e+06 µm³, Wadell 0.993, warnings: 0
grain 2 (light): volume 2.637e+06 µm³, Wadell 0.990, warnings: 0
grain 3 (heavy): volume 2.116e+06 µm³, Wadell 0.998, warnings: 0
```

The grey meshing has no terraces: the Wadell sphericity is close to 1 and there is no
warning, because it is reliable from about 20 voxels across. The volumes are 2 to 4 %
below those of the exact spheres. The segmented grains already have 1 to 2.4 % fewer
voxels than the exact ones (overlap 0.975 to 0.988 in step 8), so part of the difference
comes from the segmentation, not from the meshing.

### 10. Scans larger than the memory

A whole scan does not fit in memory during the segmentation (about 30 bytes per voxel at
its peak). `VolumeSource` opens the scan without reading it, and `segment_source`
segments it in blocks within a memory budget, by default half of the free memory. Here a
budget of 20 MB forces blocks on this small scan:

```python
source = pyshape.VolumeSource("scan/scan_slices")
blocks = pyshape.segment_source(source, classes, memory=20e6, voxel_size=VOXEL_SIZE,
                                smooth_sigma=1.0, min_region=27, split="watershed", h=2,
                                min_voxels=50)
print(blocks.settings["parallel"]["text"])
print("same labels as one pass:", np.array_equal(blocks.labels, segmentation.labels))
```

```text
1 process, 2 blocks of 80 × 90 × 82 voxels (49% extra work in the margins)
same labels as one pass: True
```

For a real scan, `allocate=` keeps the labels in a file on disk instead of memory,
`workers=N` segments blocks in N processes, and `progress=` and `cancel=` report and
stop the work; see
[`examples/07_whole_scan_in_blocks.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/07_whole_scan_in_blocks.py)
and [Whole scans and memory](scans.md). The same segmentation and analysis from the
command line:

```bash
pyshape-voxel scan/scan_slices --voxel-size 6.2 --units um --output-units um \
    --class light:17501:32000 --class heavy:32001:50000 \
    --ignore oxide:50001:max --ignore wall:13000:17000 \
    --min-region 27 --h 2 --min-voxels 50 --meshing grey --summary --export-stl
```

## Next

- [µCT scans and labelled images](scans.md): the segmentation step by step, blocks and
  processes, and the meshing options.
- [Choosing the settings](settings.md#scans): voxel size, meshing, minimum grain size,
  border grains and the watershed depth.
- [Python API](python-api.md): `load_labels`, `analyze_labels`, `segment_volume`,
  `segment_source` and the other functions.
