# Synthetic µCT scan

A small greyscale scan of grains of known size, and their exact labelled
image, made by `examples/make_synthetic_scan.py` (fixed seed). Use it to try
the **Scan (µCT)** page of `pyshape-web` and the `pyshape-voxel` command on a
case whose answer is known.

| File | Content |
|---|---|
| `scan_slices/slice_000.tif` … `slice_079.tif` | 80 slices of 90 × 110 voxels, 16-bit greyscale |
| `labels.npy` | the exact labels (uint8): 1–4 as below, 0 elsewhere |

The grey levels imitate a dry sand scan: pores at about 10 000, a container
wall at 15 000 (x ≥ 100), edges blurred by a Gaussian of σ = 1 voxel, and
noise of standard deviation 1 500.

| Label | Grain | Centre (x, y, z) | Radius (voxels) | Grey level | Voxels |
|---|---|---|---|---|---|
| 1 | light sphere | 40, 30, 25 | 15 | 25 000 | 14 147 |
| 2 | light sphere, touching 1 | 40, 30, 52 | 14 | 25 000 | 11 422 |
| 3 | heavy sphere | 40, 65, 55 | 13 | 40 000 | 9 171 |
| 4 | dense inclusion ("oxide") | 40, 70, 20 | 9 | 60 000 | 3 071 |

## Try it

The [scan tutorial](../../../docs/tutorial-scan.md) goes through these steps on the Scan
page, with a picture of each.

On the Scan page, choose the `scan_slices` folder, give a voxel size (for
example 6.2 µm, the voxel size of the dataset below) and define the classes
`light` 17 501–32 000 and `heavy` 32 001–50 000 (particle), `oxide` 50 001–max
and `wall` 13 000–17 000 (ignore). The light class starts half-way between the
pores (10 000) and the light grains (25 000), just above the wall: each grain's
surface is put half-way between the pores and the grain, but never below the
class's lower bound, so from 20 000 the light grains would lose their outer
voxel layer (overlap 0.86 instead of 0.97–0.99). With watershed h = 2 and at least 50 voxels
per grain, the segmentation finds three grains (two light, one heavy); the
oxide is left out and the wall is marked as ignored. The same on the command
line:

    pyshape-voxel examples/assets/synthetic_scan/scan_slices --voxel-size 6.2 --units um \
        --class light:17501:32000 --class heavy:32001:50000 \
        --ignore oxide:50001:max --ignore wall:13000:17000 \
        --min-region 27 --h 2 --min-voxels 50 --summary

`labels.npy` is a labelled image of the same grains (no segmentation needed):

    pyshape-voxel examples/assets/synthetic_scan/labels.npy --voxel-size 6.2 --units um

Add `--memory 0.02` to see the segmentation done in blocks, as for a scan
larger than the memory.

## A real use case

The Scan workflow was tested on the dry natural sand scan of the dataset of
Nadimi et al. (2024), *Micro computed tomography images of capillary actions
in rough and irregular granular materials*, Scientific Data 11, 78,
<https://doi.org/10.1038/s41597-024-02925-w>: 48 tomograms of glass beads
and sands at 6.2 µm voxels, from dry to brine-saturated states.
