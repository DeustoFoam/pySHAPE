# Glossary

Short definitions of the terms these pages use, as pySHAPE defines them; where a
textbook uses a term differently, the pySHAPE meaning is given. The formulas are in
[Result keys](result-keys.md), and the last column says where each term is explained.

## Principal dimensions

| Term | Meaning | See |
| --- | --- | --- |
| S, I, L | The short, intermediate and long principal dimensions, S ≤ I ≤ L: the edges of a box around the particle, or the full axes of an equivalent ellipsoid. `axes` chooses the method; every index computed from them inherits it. | [Descriptor guide](descriptors.md#principal-dimensions-boxes) |
| Principal dimensions | The three lengths S, I, L. Results group them under "Principal dimensions (method)". | [Choosing the settings](settings.md#principal-dimensions-axes) |
| Oriented bounding box (OBB) | A box that contains the particle and may be rotated with it. The PCA box and the minimal boxes are oriented boxes; their edges are S, I, L. | [Descriptor guide](descriptors.md#principal-dimensions-boxes) |
| Axis-aligned bounding box (AABB) | The box along the X, Y and Z axes of the file (`axes="aabb"`). It changes when the particle is rotated. | [Result keys](result-keys.md#methods-for-the-principal-dimensions-axes) |
| PCA box | The box along the principal directions of the vertex coordinates (`axes="pca"`, the default; SHAPE's `PCA_points`). Fast, but not unique for symmetric particles such as cubes and spheres. | [Descriptor guide](descriptors.md#principal-dimensions-boxes) |
| Minimum-volume box | The box of least volume that contains the particle (`axes="min_volume"`; SHAPE's default). Independent of orientation; slower. | [Choosing the settings](settings.md#principal-dimensions-axes) |
| Minimum-surface-area box, minimum-edge-sum box | The boxes of least area 2(SI + SL + IL) and of least S + I + L (`min_surface_area`, `min_sum_edges`). | [Result keys](result-keys.md#methods-for-the-principal-dimensions-axes) |
| Inertia-equivalent ellipsoid | The uniform ellipsoid with the particle's volume and principal moments of inertia (`axes="inertia_ellipsoid"`). No fitting; needs a closed surface; for a cuboid its axes are √(5/3) times the sides. | [Descriptor guide](descriptors.md#principal-dimensions-ellipsoids) |
| Fitted ellipsoid | The ellipsoid fitted algebraically to the vertices by least squares, as in SHAPE, with area weights (`axes="fitted_ellipsoid"`). On angular, flat or elongated particles it can exaggerate the flatness or give no ellipsoid. | [Descriptor guide](descriptors.md#principal-dimensions-ellipsoids) |
| Geometric ellipsoid | The ellipsoid closest to the surface, by least squares on the distance (`axes="geometric_ellipsoid"`). Always an ellipsoid, and nearly independent of the meshing. | [Descriptor guide](descriptors.md#principal-dimensions-ellipsoids) |
| Bounding sphere | The smallest sphere that contains every vertex; its diameter is `bounding_sphere_diameter`. | [Result keys](result-keys.md#results) |
| Convex hull | The smallest convex solid that contains every vertex. Convexity compares the particle with it; `convex_hull=True` analyses it instead of the particle. | [Choosing the settings](settings.md#the-convex-hull-convex_hull) |

## Size and mass properties

| Term | Meaning | See |
| --- | --- | --- |
| Volume, surface area | The volume enclosed by the closed surface, and the total area of its triangles. The volume needs a closed mesh; the area does not. | [Result keys](result-keys.md#results) |
| Centroid | The centre of volume of the solid, in the coordinates of the file. | [Result keys](result-keys.md#results) |
| Principal moments of inertia | I1 ≤ I2 ≤ I3, the eigenvalues of the inertia tensor about the centroid, for a density of 1 (length to the fifth power). | [Result keys](result-keys.md#results) |
| Equivalent diameter | The diameter of the sphere of equal volume, d = (6V/π)^(1/3). The charts use it for particle size distributions. | [Tutorial: a µCT scan](tutorial-scan.md#8-look-at-the-charts) |
| Units | `units` declares the units of the file (`as-is` keeps the coordinates and the results in the file's units); `output_units` sets the unit of the results. | [Choosing the settings](settings.md#units) |

## Form

| Term | Meaning | See |
| --- | --- | --- |
| Form | The overall proportions of a particle, as opposed to its roundness and its roughness. The shape results of pySHAPE describe form. | [Result keys](result-keys.md#groups-of-results) |
| Wadell sphericity | The surface area of the sphere of equal volume divided by the particle's surface area (Wadell, 1932; "degree of true sphericity"): 1 for a sphere, smaller otherwise. Needs a closed mesh, no box. | [Result keys](result-keys.md#results) |
| Krumbein sphericity | (I S / L²)^(1/3), from the principal dimensions only (Krumbein's intercept sphericity). | [Result keys](result-keys.md#results) |
| Convexity | The volume of the particle divided by the volume of its convex hull: 1 for a convex particle. | [Result keys](result-keys.md#results) |
| Zingg ratios | S/I (small for flat particles) and I/L (small for elongated particles). | [Descriptor guide](descriptors.md#zingg-diagram-and-form-classes) |
| Flatness, elongation | Indices from S, I, L, 0 for S = I and for I = L respectively, after Kong and Fonseca (2018), Potticary et al. (2015) and Angelidakis et al. (2022). The flatness and elongation of Angelidakis et al. define the default form classes. | [Result keys](result-keys.md#results) |
| Surface orientation tensor | The area-weighted average of n nᵀ over the unit normals n of the triangles (Bagi and Orosz, 2020). Its eigenvalues f1 ≥ f2 ≥ f3 sum to 1; it needs no box. | [Descriptor guide](descriptors.md#surface-orientation-tensor-c-f-e) |
| C, F, E | Compactness C = f3/f1, flakiness F = (f1 − f2)/f1 and elongation E = (f2 − f3)/f1, from the surface orientation tensor (Orosz et al., 2021); C + F + E = 1. SHAPE calls F flatness. | [Descriptor guide](descriptors.md#surface-orientation-tensor-c-f-e) |
| Zingg diagram | A chart of the particles by S/I (across) and I/L (up), as Angelidakis et al. (2022, Fig. 6), divided into the four form classes. | [Descriptor guide](descriptors.md#zingg-diagram-and-form-classes) |
| Form class | Compact, flat, bladed or elongated. After Angelidakis et al. (2022), the default: flat when their flatness is above 0.2, elongated when their elongation is, bladed when both are, compact otherwise. After Zingg (1935): the same with S/I and I/L below 2/3. A value on a boundary counts as compact. | [Choosing the settings](settings.md#form-classes-classification) |
| Roughness | The areal parameters Sq, Sa, Sdq, Ssk and Sku of a measured height map (`roughness_functions(z, dx, dy)`), as in SHAPE. They are not computed from the particle mesh. | [Analysing particles](analysis.md#analyze-arrays-or-call-individual-functions) |
| Roundness | The sharpness of a particle's corners and edges. Neither pySHAPE nor SHAPE computes it. | — |

## Meshes

| Term | Meaning | See |
| --- | --- | --- |
| Triangle mesh | The surface of a particle as vertices and triangles (faces). Every input becomes one: a tetrahedral mesh by its boundary, a point cloud by its convex hull. | [Input formats](formats.md#tetrahedral-meshes-and-point-clouds) |
| Closed (watertight) mesh | A mesh in which every edge belongs to exactly two triangles. Volume, inertia and the results that use them need one. | [Open meshes](open-meshes.md) |
| Open mesh | A mesh with an edge used by one triangle only (a boundary). Its volume-based results are unavailable, with a warning that says whether the openings look like small gaps or like holes. | [Open meshes](open-meshes.md) |
| Non-manifold edge | An edge used by more than two triangles. The mesh is then treated as open. | [Open meshes](open-meshes.md) |
| Gap, hole | Openings whose boundary vertices all lie within a small tolerance (by default 1e-3 times the median edge length) of another boundary vertex are gaps, which `pyshape-repair` can close in a copy of the file; wider openings are holes, which it does not fill. | [Open meshes](open-meshes.md) |
| Shell | A set of triangles connected through shared edges. Each closed shell is oriented with its normals outwards before the analysis. | [Analysing particles](analysis.md#get-the-surface-that-is-analysed) |
| Solid union | How several closed shells are combined by default (`cavities="fill"`): overlapping material counts once and internal surfaces are left out, as for the spheres of a clump. | [Choosing the settings](settings.md#several-shells-cavities) |
| Nested shells, cavities | With `cavities="keep"`, a shell inside another shell is a cavity, and a shell inside a cavity a solid island. Volume, inertia and area then refer to the material, the form results to the outer envelope; `porosity` is the cavity volume divided by the envelope volume. | [Choosing the settings](settings.md#several-shells-cavities) |
| Even-odd rule | The rule that decides which nested shells are cavities: a shell inside an odd number of other shells is a cavity, inside an even number a solid, whatever its winding in the file. | [Choosing the settings](settings.md#several-shells-cavities) |
| Envelope | The outer surface of a particle with its cavities filled. | [Result keys](result-keys.md#results) |
| Terraced mesh | A mesh that follows the faces of voxels, in steps. Its surface area is too large (about 9 % for a mask mesh) and its Wadell sphericity too small. | [Descriptor guide](descriptors.md#meshing-of-voxels) |
| Taubin smoothing | A filter that alternates a shrinking and an inflating smoothing step, so it removes terraces while keeping the volume almost unchanged (`smoothing=N` passes; Taubin, 1995). | [Choosing the settings](settings.md#terraced-meshes-smoothing) |
| Decimation, mesh reduction | Reducing a mesh to fewer faces by quadric edge collapse (Garland and Heckbert, 1997), optionally correcting it to the volume, centroid and inertia of the full mesh (`simplify_mesh`, `decimate=N`). | [Mesh reduction](simplify.md#how-it-works) |

## Scans and labelled images

| Term | Meaning | See |
| --- | --- | --- |
| Voxel, voxel size | A voxel is one cell of a 3D image. The voxel size (one value, or the XY pixel size and the Z spacing) is always given by the user, never read from the files; every length scales with it. | [Choosing the settings](settings.md#scans) |
| Greyscale scan | A µCT image whose voxel values (grey values) measure the density of the material. pySHAPE segments it into grains. | [µCT scans](scans.md) |
| Labelled image | A 3D image with one integer per grain and 0 for the background, as written by segmentation programs. pySHAPE analyses each label as a grain. | [µCT scans](scans.md) |
| Segmentation | Turning a greyscale scan into a labelled image: a Gaussian filter, grey-level classes, a noise rule and a watershed (`segment_volume`). | [µCT scans](scans.md) |
| Grey-level class | A range of grey values that defines a kind of particle, or one to ignore. Voxels at or above the lowest bound of the particle classes are solid; each grain belongs to the class of the median grey value of its interior. | [Tutorial: a µCT scan](tutorial-scan.md#3-say-what-a-particle-is) |
| Distance map | For each solid voxel, its distance to the nearest background voxel. Grains are started at its maxima. | [Choosing the settings](settings.md#scans) |
| Watershed, h | The watershed splits touching grains along the saddles of the distance map, starting a grain at each maximum that rises at least h voxels above its surroundings (default 4). A small h splits elongated grains, a large h merges touching ones. | [Choosing the settings](settings.md#scans) |
| Region, border grains | The region is the part of the scan that is segmented and analysed. A grain that touches its border is truncated; `exclude_border` leaves such grains out. | [Choosing the settings](settings.md#scans) |
| Blocks | Parts of a region larger than the memory limit, segmented one after another (or in several processes) with an overlapping margin, so that each grain is segmented whole by one block. | [Troubleshooting](troubleshooting.md#large-scans-and-memory) |
| Marching cubes | The algorithm that turns the voxels of a grain into a triangle mesh. | [Descriptor guide](descriptors.md#meshing-of-voxels) |
| Meshing: mask, blur, grey | How a grain is meshed: from its voxels (`mask`, the default; terraced), from its voxels blurred by a Gaussian (`blur`), or from the grey values of the scan around it (`grey`, the most accurate). | [Choosing the settings](settings.md#scans) |
| Voxels across | The equivalent diameter of a grain in voxels. Below 50 (mask), 30 (blur) or 20 (grey) voxels across, a grain gets a warning (40 or 30 for the mask with 10 or 20 smoothing passes, 30 for the smoothed grey surface): its volume may be off by more than 2 % and S, I, L by more than 5 %. | [Validation](validation.md#meshing-voxels) |
| Minimum grain size | `min_voxels`: grains with fewer voxels are skipped. | [Choosing the settings](settings.md#scans) |

## Results and charts

| Term | Meaning | See |
| --- | --- | --- |
| Result key | The stable name of a result (`volume`, `zingg_SI`, ...) in Python, the CSV and JSON files and the HTTP API. | [Result keys](result-keys.md) |
| Unavailable result | A result that cannot be computed for a particle (e.g. the volume of an open mesh). Its value is empty (`None`, `null`) and an error says why. | [Input and result contract](results.md) |
| Histogram, cumulative curve | The distribution of one result over the analysed particles, and the share of particles below each value, by number (each particle counts once) or by volume (each counts with its volume, as in a sieve analysis). | [Tutorial: particles](tutorial-particles.md#9-histograms-and-cumulative-curves) |
| D10, D50, D90 | The values of a result below which 10, 50 and 90 % of the particles lie on the cumulative curve, by number or by volume. D50 by number is the median. | [Tutorial: particles](tutorial-particles.md#9-histograms-and-cumulative-curves) |
