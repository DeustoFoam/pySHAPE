# Descriptor guide

What some of the descriptors measure, shown on synthetic particles. The definitions,
formulas and references are in [Result keys](result-keys.md), and the conditions on the
input in the [Input and result contract](results.md). Every figure and number on this page
comes from `python tools/make_figures.py` (it needs matplotlib, which pySHAPE does not
install), which draws the particles, analyses them with pySHAPE and prints the numbers.

## Principal dimensions: boxes

The short, intermediate and long dimensions S ≤ I ≤ L are the edges of a box around the
particle (or the axes of an equivalent ellipsoid, see [below](#principal-dimensions-ellipsoids)).
The box can be oriented in several ways (`axes=`).

**PCA box** (`axes="pca"`, the default): aligned with the principal directions of the
vertices. It is fast, but the principal directions follow how the vertices are spread, not
the outline, so the box need not fit tightly. **Minimum-volume box** (`axes="min_volume"`):
the box of least volume, found by searching orientations (needs SciPy). Here, for an
L-shaped prism 0.8 thick, the PCA box is turned by about 20° and measures
0.80 × 2.62 × 4.61 (volume 9.68), the minimum-volume box 0.80 × 2.50 × 4.00 (volume 8.00):

![An L-shaped particle seen along its short axis, with its PCA box (turned, dashed) and its minimum-volume box (aligned with the outline, solid)](images/guide-boxes.png)

**Boxes of symmetric particles are not unique.** For a cube (or any Platonic solid) the
vertices spread equally in every direction, so every direction is a principal direction and
the PCA box depends on rounding and on the orientation of the cube. Over 400 random
orientations of a unit cube, its PCA box volume ranges from 1.30 to 4.56 (median 3.54); the
minimum-volume box is the cube itself, volume 1, in every orientation. Use a minimal box
(`min_volume`, `min_surface_area`, `min_sum_edges`) or the inertia-equivalent ellipsoid for
particles that are close to symmetric.

![Histogram of the PCA box volume of a unit cube over 400 random orientations, spread between 1.3 and 4.6, against the minimum-volume box, 1 in every orientation](images/guide-cube-pca.png)

## Zingg diagram and form classes

The Zingg diagram places a particle by S/I (across) and I/L (up), as the Single particle,
Batch and Scan pages draw it: flat particles at the top left, compact at the top right,
bladed at the bottom left, elongated at the bottom right. Two classifications divide it
(`classification=`):

- **Zingg (1935)**: S/I and I/L at 2/3 (dashed lines);
- **Angelidakis et al. (2022)**, the default: their flatness and elongation (results
  `angelidakis_flatness`, `angelidakis_elongation`) at 0.2 (solid curves).

The compact regions nearly coincide (the Angelidakis one is slightly larger), but the
schemes differ for flat and elongated particles: the 3:2:1 ellipsoid (S/I 0.500,
I/L 0.667) is bladed by Zingg and flat by Angelidakis et al. The classes of the particles
below (minimum-volume box), as Angelidakis et al. / Zingg:

| Particle | S/I | I/L | Class |
| --- | --- | --- | --- |
| cube | 1.000 | 1.000 | compact / compact |
| ellipsoid 3:2:1 | 0.500 | 0.667 | flat / bladed |
| cuboid 4:2:1 | 0.500 | 0.500 | bladed / bladed |
| disc (cylinder, diameter 4, height 0.5) | 0.125 | 1.000 | flat / flat |
| rod (cylinder, diameter 0.8, length 4) | 1.000 | 0.200 | elongated / elongated |
| rough particle (`examples/assets/synthetic/rough_particle.stl`) | 0.737 | 0.590 | elongated / elongated |

![Zingg diagram, S/I across and I/L up, with the Zingg (1935) lines at 2/3, the Angelidakis et al. (2022) curves at 0.2, and six synthetic particles](images/guide-zingg.png)

The ratios depend on how S, I, L are measured: a class from the PCA box, the
minimum-volume box or an ellipsoid can differ for the same particle.

## Surface orientation tensor: C, F, E

The surface orientation tensor (Bagi and Orosz, 2020; Orosz et al., 2021) averages the
directions of the surface normals, weighted by area. Its eigenvalues f1 ≥ f2 ≥ f3 give
compactness C = f3/f1, flakiness F = (f1 − f2)/f1 and elongation E = (f2 − f3)/f1, with
C + F + E = 1. They need no box: they describe how the surface faces, not the outline.

![Stacked bars of C, F and E for six particles: sphere all C; disc mostly F; rod mostly E; cuboid 4:2:1 0.25, 0.50, 0.25; rough particle about a third each; torus half C, half F](images/guide-orientation.png)

The sphere is all compactness (C 1.000), the disc mostly flakiness (F 0.875) and the rod
mostly elongation (E 0.800). For a box, the values are fixed by its face areas: the
4:2:1 cuboid gives C 0.250, F 0.500, E 0.250. The torus shows the difference from the
box-based classes: flat by its box (S/I 0.25), its surface still faces every direction
around its ring, so C 0.501, F 0.499.

## Meshing of voxels

A grain of a labelled image or a segmented scan is meshed before it is analysed
(`meshing=`, see [scans](scans.md)). The mesh of the label mask (`mask`, the default)
follows the faces of the voxels, so it is terraced: its surface area is too large, and the
Wadell sphericity too small, at every resolution. Blurring the mask before meshing (`blur`)
or meshing the grey values of the scan (`grey`) gives a smooth surface. Here, for a sphere of
radius 8 voxels in an ideal scan (each voxel's grey value is the fraction of it inside the
sphere), one section through the meshes:

![Section of a sphere of radius 8 voxels: the grey values of the scan, the exact circle, and the outlines of the mask, blurred-mask and grey meshes](images/guide-meshing.png)

| Meshing | Volume | Surface area | Wadell sphericity |
| --- | --- | --- | --- |
| `mask` | −1.0 % | +8.0 % | 0.919 |
| `blur` (σ 0.7 voxel) | −3.2 % | −0.7 % | 0.986 |
| `grey` | −1.4 % | −0.4 % | 0.995 |

The exact sphere has sphericity 1. The errors at other resolutions, and for a non-ideal
scan, are in the voxel study of [`validation/`](https://github.com/DeustoFoam/pySHAPE/blob/main/validation/README.md).

## Principal dimensions: ellipsoids

S, I, L can also be the full axes 2c ≤ 2b ≤ 2a of an equivalent ellipsoid. These are not
enclosing dimensions, so their ratios are not directly comparable with box-based ones.

- **Inertia-equivalent** (`inertia_ellipsoid`): the uniform ellipsoid with the particle's
  volume and principal moments of inertia; no fitting, and for a cuboid the ratios equal
  the box ratios.
- **Algebraic fit** (`fitted_ellipsoid`, as SHAPE): a least-squares quadric through the
  vertices. Fast, but on angular, elongated or flat particles it exaggerates the flatness and
  elongation, changes with the meshing, or is not an ellipsoid at all.
- **Geometric fit** (`geometric_ellipsoid`): the ellipsoid closest to the surface, sampled
  evenly over the triangles; always an ellipsoid, and nearly independent of the meshing
  (needs SciPy).

![The three ellipsoids of a 4 × 2 × 1 cuboid and of a rod, seen along S](images/guide-ellipsoids.png)

| Particle | Inertia-equivalent S/I, I/L | Algebraic fit S/I, I/L | Geometric fit S/I, I/L |
| --- | --- | --- | --- |
| cuboid 4 × 2 × 1, 98 vertices | 0.500, 0.500 | 0.366, 0.363 | 0.509, 0.523 |
| rod, radius 0.4, length 4 | 1.000, 0.173 | none (hyperboloid) | 1.000, 0.183 |

When the algebraic fit is not an ellipsoid, S, I, L and every index derived from them are
reported as unavailable, with the reason.
