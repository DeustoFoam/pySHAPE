# Validation

pySHAPE is checked against exact solutions, against the original MATLAB SHAPE
on the same meshes, and for its own approximations (meshing voxels, reducing
meshes). This page summarises the results; the scripts, how to run them and
the full tables are in [`validation/`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md), and every
number below comes from the committed files in `validation/results/`.

## Exact solutions

| Benchmark | Result |
| --- | --- |
| Platonic solids: area, volume, Wadell sphericity, convexity, surface orientation tensor | Exact to rounding (largest error 7e-15). |
| Platonic solids rotated 50 times: S, I, L | The minimum-volume box gives the same lengths at every rotation (to 1e-15); the PCA box changes by up to 38 %, as PCA directions are not unique for these shapes. |
| Sphere and three ellipsoids, 80 to 327 680 faces | Area (elliptic integrals), volume, inertia, orientation tensor and axes converge to the exact values as the mesh is refined (`convergence.csv`). |
| Ring torus of Table 3 of the SHAPE paper | Within 0.09 % of theory (the error of the mesh), and equal to SHAPE and MeshLab to the digits they report. |
| Spheres with satellites (solid union) | Volume within 0.21 % of the exact lens formulas; summing the sphere volumes instead would be off by up to 4.5 %. |
| Worked cuboid examples of Angelidakis et al. (2022) | Flatness and elongation equal to the published values (to 4e-15). |
| Rotation, translation, scaling, re-indexing, winding reversal | Results unchanged (largest deviation 6e-15). |

## Comparison with the original SHAPE

33 particles (Platonic solids, sphere and ellipsoids, the torus, multi-sphere
particles and 20 random irregular particles) were analysed by pySHAPE and by
SHAPE in MATLAB on the same meshes:

- surface-based results (area, volume, inertia, Wadell sphericity, convexity,
  C, F, E) and the PCA box with the indices from it agree to 5e-12 (relative);
- the minimum-volume box differs by up to 0.3 % in S, I, L, as the two
  programs search for it differently; the flatness and elongation indices
  computed from it by up to 3.8 %.

The steps (export, the MATLAB script, the comparison) are in
[`validation/README.md`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md#cross-validation-against-the-original-matlab-shape).

## Meshing voxels

`validation/voxel_study.py` (issue #43) voxelised a sphere, a 3:2:1 ellipsoid,
a 4:2:1 cuboid and an irregular particle at 10 to 100 voxels across
(equivalent diameter), at random orientations and sub-voxel offsets (5
repeats), meshed each with every method and compared the results with those of
the original mesh. The figure shows the largest error over the 4 particles and
5 repeats at each size:

![Largest error of volume, surface area and S, I, L against voxels across, one line per meshing: the volume of every meshing is within 2 % from 20 voxels across (blur from 30); the surface area of the mask stays about 9 % too large at every size while the other meshings fall below 3 % from 30 to 50 voxels; S, I, L fall below 5 % from 20 voxels across for grey, 30 for blur and the mask with 20 Taubin passes, 40 with 10 passes, and 50 for the mask](images/voxel-resolution.png)

Errors at 30 and 100 voxels across (volume and area relative; Wadell sphericity
and C absolute):

| Meshing | Volume | Surface area | Wadell sphericity | C | Reliable from |
| --- | --- | --- | --- | --- | --- |
| mask (default) | 0.5 % / 0.0 % | +9 % / +9 % | −0.08 / −0.08 | 0.22 / 0.16 | 50 voxels |
| mask, 20 Taubin passes | 0.3 % / 0.0 % | 2.7 % / 0.8 % | 0.02 / 0.005 | 0.03 / 0.05 | 30 voxels |
| blur (σ = 0.7) | 1.3 % / 0.1 % | 3.9 % / 1.3 % | 0.02 / 0.01 | 0.04 / 0.06 | 30 voxels |
| grey (ideal scan) | 0.6 % / 0.1 % | 2.9 % / 0.6 % | 0.02 / 0.004 | 0.015 / 0.009 | 20 voxels |

"Reliable from" is the size from which the volume was within 2 % and S, I, L
(PCA and minimum-volume boxes) within 5 % for every case
(`voxel_min_across.json`); flat particles set it, as their short side is a
fraction of the equivalent diameter. A grain smaller than that gets a warning
(`MIN_VOXELS_ACROSS_BY_MESHING`). The form class was right in every case. The
grey meshing here used an ideal scan (the fraction of each voxel inside the
particle); in a real scan, blur and noise add their own error, and the Gaussian
filter of the segmentation moves the surface of a convex grain inwards by about
σ²/R voxels. Which meshing to use is discussed in
[scans.md](scans.md#from-ct-to-pyshape-scans-and-labelled-images).

The figure is drawn from `validation/results/voxel_resolution.csv` by
`python validation/plot_voxel_resolution.py` (needs matplotlib).

## Reducing meshes

How to reduce meshes is explained in [Mesh reduction and the Simplify page](simplify.md).
`validation/simplify_study.py` (issue #48) reduced five fine meshes (a sphere,
a 3:2:1 ellipsoid and an ellipsoid with bumps, all with 81 920 faces, and two
voxel meshes of 80 voxels across) with `simplify_mesh` to 50 000 down to 200
faces, without and with the exact correction of volume, centroid and inertia:

- without correction, the volume falls by about 0.1 % at 5000 faces, 0.5 % at
  1000 and 1–3.5 % at 200; every particle meets the tolerances (volume 1 %,
  S, I, L 2 %) down to 1000 faces;
- with the correction, the volume and the inertia-equivalent ellipsoid are
  exact and the limit is 500 faces (the PCA box then changes by up to about
  1 %);
- the surface area of the voxel meshes falls by 5–9 % below 5000 faces, with or
  without the correction, as the terraces of the voxels disappear; that of the
  smooth meshes by less than 1 %.

## Versions

The committed results of the exact-solution benchmarks and of the comparison
with SHAPE were produced with pySHAPE 0.1.0 (Python 3.12, NumPy 2.5, SciPy
1.18) and SHAPE in MATLAB R2024b on Windows 11; the voxel study with pySHAPE
0.3.0. Each script records what it needs to be rerun in
[`validation/README.md`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md).
