# Examples gallery

The repository has short scripts in
[`examples/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples), each showing one
task with the pySHAPE Python library, from reading the data to using the results. This
page shows each one: a picture of its data, what it does, the extras it needs, how to run
it and part of what it prints. The numbered examples build on each other; read them in
order. They use only the data in
[`examples/assets/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples/assets)
(described [below](#the-data-of-the-examples)), need nothing downloaded, and print the
same numbers on every run.

The examples need a copy of the repository, for their data. Install pySHAPE from it with
the extras the examples need, then run them from the repository root:

```bash
git clone https://github.com/DeustoFoam/pySHAPE.git
cd pySHAPE
python -m pip install -e ".[analysis,mesh,voxel]"   # covers every example
python examples/01_single_particle.py
```

Files are written to `examples/output/<example name>/` (not tracked by git).
`tests/test_examples.py` runs every example, so they keep working as the library
changes. The pictures on this page are made by `tools/make_gallery.py` from the same data.

## The numbered examples

<div class="grid cards" markdown>

-   ![The rough particle and its PCA box](images/gallery-01-single-particle.png){ loading=lazy }

    **1. One particle:
    [`01_single_particle.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/01_single_particle.py)**

    ---

    Reads an STL file, analyses it and prints the standard selection of results, group
    by group, with their units. The coordinates are given in millimetres and the results
    asked for in millimetres. Saves the results as a CSV file.

    Extras: `analysis`

    ```bash
    python examples/01_single_particle.py
    ```

    ```text
    Size and mass properties
      Surface area                                       15.2764  mm²
      Volume (mesh)                                      4.78955  mm³
    ...
    Principal dimensions (PCA box)
      Short axis S (PCA)                                 1.46007  mm
      Intermediate axis I (PCA)                          2.00968  mm
      Long axis L (PCA)                                  3.35399  mm
    ```

-   ![A turned 4 x 2 x 1 box and its axis-aligned box](images/gallery-02-units-and-boxes.png){ loading=lazy }

    **2. Units and boxes:
    [`02_units_and_boxes.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/02_units_and_boxes.py)**

    ---

    The 4 × 2 × 1 box, turned so that it is not aligned with x, y, z, measured by every
    `axes` method. The PCA and minimum boxes find 1 × 2 × 4 mm; the axis-aligned box does
    not; the ellipsoids differ from the boxes by a factor that depends on the shape. Also
    shows `units` and `output_units`.

    Extras: `analysis`

    ```bash
    python examples/02_units_and_boxes.py
    ```

    ```text
    method                    S        I        L   Zingg S/I, I/L
    pca                  1000.0   2000.0   4000.0 µm   0.500, 0.500
    min_volume           1000.0   2000.0   4000.0 µm   0.500, 0.500
    aabb                 3165.0   3501.7   4464.1 µm   0.904, 0.784
    inertia_ellipsoid    1291.0   2582.0   5164.0 µm   0.500, 0.500
    ```

-   ![Eight synthetic particles](images/gallery-03-batch-folder.png){ loading=lazy }

    **3. A folder of particles:
    [`03_batch_folder.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/03_batch_folder.py)**

    ---

    Analyses a folder of eight particles with `analyze_folder`, with one progress line
    per file, and writes one CSV file per particle and a summary table. Reads the summary
    back with the `csv` module, and with pandas if it is installed. The open ellipsoid
    has no volume, so its volume-based results are empty.

    Extras: `analysis` (pandas optional)

    ```bash
    python examples/03_batch_folder.py
    ```

    ```text
    file                         volume [mm^3]    Wadell  convexity
    cuboid_4_2_1.stl                     8.000     0.691     1.000
    open_ellipsoid.stl                     n/a       n/a       n/a
    rough_particle.stl                   4.790     0.899     0.994
    torus_3_1.stl                       58.449     0.617     0.651
    ```

-   ![The hollow sphere cut open, the torus and a section of its convex hull](images/gallery-04-cavities-and-convex-hull.png){ loading=lazy }

    **4. Cavities and the convex hull:
    [`04_cavities_and_convex_hull.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/04_cavities_and_convex_hull.py)**

    ---

    A sphere with a concentric cavity, analysed with `cavities="fill"` (a solid sphere)
    and `cavities="keep"` (one cavity, porosity 0.125). Then a torus and its convex hull,
    analysed as a particle with `convex_hull=True`. See
    [Several shells](settings.md#several-shells-cavities).

    Extras: `analysis,mesh`

    ```bash
    python examples/04_cavities_and_convex_hull.py
    ```

    ```text
    hollow_sphere, cavities='keep'
      volume             3.63365
      n_cavities         1
      porosity           0.125
    torus_3_1: particle vs its convex hull
      volume               58.449   89.793
      convexity             0.651    1.000
    ```

-   ![A slice of the labelled image: grains 1 to 4](images/gallery-05-labelled-image.png){ loading=lazy }

    **5. A labelled image:
    [`05_labelled_image.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/05_labelled_image.py)**

    ---

    Reads a labelled 3D image (0 for the background, 1, 2, 3, … for the grains) with
    `load_labels`, meshes and analyses every grain with `analyze_labels`, and saves each
    grain as STL. The volumes are within 1 % of the exact spheres; the Wadell sphericity
    is near 0.92 because a surface made from voxels is terraced.

    Extras: `voxel`

    ```bash
    python examples/05_labelled_image.py
    ```

    ```text
    label  voxels  across  volume [µm³]  exact [µm³]  Wadell
        1   14147    30.0      3.36e+06     3.37e+06    0.92
        2   11422    27.9      2.72e+06     2.74e+06    0.93
        3    9171    26.0      2.18e+06     2.19e+06    0.92
        4    3071    18.0      7.27e+05     7.28e+05    0.92
    ```

-   ![A slice of the scan and the segmented grains](images/gallery-06-segment-a-scan.png){ loading=lazy }

    **6. Segment a scan:
    [`06_segment_a_scan.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/06_segment_a_scan.py)**

    ---

    Segments a greyscale µCT scan by grey-level classes with `segment_volume`: two
    particle classes, and the dense inclusion and the container wall ignored. Checks each
    grain against the exact labels (overlap 0.97 to 0.99), then analyses the grains with
    their class. See [µCT scans](scans.md) and the [scan tutorial](tutorial-scan.md).

    Extras: `voxel`

    ```bash
    python examples/06_segment_a_scan.py
    ```

    ```text
    counts: {'regions': 4, 'dropped_small': 0, 'dropped_ignored': 1, ...
      grain 1 (light): exact grain 1, overlap 0.98
      grain 2 (light): exact grain 2, overlap 0.97
      grain 3 (heavy): exact grain 3, overlap 0.99
      grain 1: light volume 3.32e+06 µm³, Wadell sphericity 0.92
    ```

-   ![A slice of the scan with the grains and the seam between two blocks](images/gallery-07-whole-scan-in-blocks.png){ loading=lazy }

    **7. A whole scan in blocks:
    [`07_whole_scan_in_blocks.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/07_whole_scan_in_blocks.py)**

    ---

    A scan larger than the memory: `segment_source` reads blocks within a memory budget
    (here 20 MB, which cuts this small scan in two), writes the labels to a file on disk,
    reports its progress and can be stopped. Checks that the blocks give the same grains
    as one pass, then analyses the grains in parallel processes.

    Extras: `voxel`

    ```bash
    python examples/07_whole_scan_in_blocks.py
    ```

    ```text
      segmenting: 1/2
      segmenting: 2/2
    counts: {... 'light': 2, 'heavy': 1, 'duplicates_at_block_seams': 0, 'cut_by_blocks': 0}
    same labels as one pass: True
      grain 1 (light): volume 3.32e+06 µm³, Wadell sphericity 0.92
    ```

-   ![Cumulative size distribution by number and by volume](images/gallery-08-results-in-code.png){ loading=lazy }

    **8. Results in code:
    [`08_results_in_code.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/08_results_in_code.py)**

    ---

    The parts of an `AnalysisResult`: values, units, unavailable values with the reason,
    warnings, a dict and CSV text. Then keeps the closed, nearly convex particles of the
    folder and computes D10, D50 and D90 of their equivalent diameter, by number and by
    volume. See [Input and result contract](results.md).

    Extras: `analysis,mesh`

    ```bash
    python examples/08_results_in_code.py
    ```

    ```text
    open_ellipsoid volume: volume requires a closed, manifold triangle mesh
    12 of 16 particles kept: cube_subdivided, cube_with_spherical_void, ...
    by number: D10 = 1.994 mm, D50 = 2.481 mm, D90 = 3.953 mm
    by volume: D10 = 2.383 mm, D50 = 4.455 mm, D90 = 5.983 mm
    ```

</div>

## Single functions

These scripts call single low-level functions on simple shapes, with no units and no
`AnalysisResult`. They need no extra.

<div class="grid cards" markdown>

-   ![Cube, icosahedron, sphere and ellipsoid with their C, F, E](images/gallery-shapes.png){ loading=lazy }

    **[`shapes_gallery.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/shapes_gallery.py)**

    ---

    Surface area and the compactness C, flakiness F and elongation E of the surface
    orientation tensor for a cube, an icosahedron, a UV sphere and an ellipsoid of
    semi-axes 1, 2, 3, built by the helpers of
    [`util_meshes.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/util_meshes.py).
    See [Surface orientation tensor](descriptors.md#surface-orientation-tensor-c-f-e).

    ```bash
    python examples/shapes_gallery.py
    ```

    ```text
    cube: area=6.000000 C=1.000000 F=0.000000 E=0.000000
    icosahedron: area=9.574541 C=1.000000 F=0.000000 E=0.000000
    uv_sphere: area=12.387741 C=0.994997 F=0.000000 E=0.005003
    ellipsoid: area=48.199641 C=0.171964 F=0.660007 E=0.168029
    ```

-   ![A box with S = 1, I = 2, L = 4](images/gallery-form-metrics.png){ loading=lazy }

    **[`form_metrics_demo.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/form_metrics_demo.py)**

    ---

    The form functions on numbers whose answer is easy to check: the Wadell sphericity
    of a sphere, the Krumbein sphericity of S, I, L = 1, 2, 4, a convexity, the
    orientation tensor of a flat square, and the two grouped functions
    `form_functions_1` and `form_functions_2`.

    ```bash
    python examples/form_metrics_demo.py
    ```

    ```text
    wadell: 1.0
    krumbein: 0.5
    convexity: 0.8
    C,F,E: 0.0 1.0 0.0
    form_functions_1: convexity 1.0000, Wadell sphericity 0.8060
    form_functions_2: Krumbein sphericity 0.5000
    form_functions_2: flatness (Potticary) 0.2857
    form_functions_2: elongation (Potticary) 0.2857
    form_functions_2: flatness (Kong-Fonseca) 0.5000
    form_functions_2: elongation (Kong-Fonseca) 0.5000
    form_functions_2: Zingg S/I 0.5000
    form_functions_2: Zingg I/L 0.5000
    ```

-   ![A tetrahedron with its face normals](images/gallery-stl-area-and-orientation.png){ loading=lazy }

    **[`stl_area_and_orientation.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/stl_area_and_orientation.py)**

    ---

    Reads an ASCII STL file (a tetrahedron with three faces on the coordinate planes)
    with `load_stl`, then computes its surface area and the C, F, E of its orientation
    tensor.

    ```bash
    python examples/stl_area_and_orientation.py
    ```

    ```text
    STL: Tetrahedron_ascii.stl
    nodes: (4, 3) faces: (4, 3)
    area: 2.3660254037844384
    C,F,E: 0.36602540378443854 0.6339745962155614 4.8074067159589083e-17
    ```

</div>

[`tetra_volume_inertia.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/tetra_volume_inertia.py)
prints the volume, centroid and inertia tensor of a single regular tetrahedron
(`volume_centroid_inertia_tensor`).

## The data of the examples

### Synthetic particles

[`examples/assets/synthetic/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples/assets/synthetic)
holds 14 particles as binary STL files, with known answers: a sphere, an ellipsoid, a
box, a cube, a tetrahedron, a torus, an irregular particle, a clump of two spheres, two
open surfaces and four solids with cavities. Its
[README](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/assets/synthetic/README.md)
says what each one tests. Below, each particle is drawn at its own scale; the four with
cavities are cut open, with the inner shells in orange.

![The 14 synthetic particles](images/gallery-assets-synthetic.png)

They are made by
[`make_synthetic_assets.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/make_synthetic_assets.py)
(NumPy only, fixed seed). The tests, the [tutorial](tutorial-particles.md) and the
[descriptor guide](descriptors.md) use them too.

### Synthetic µCT scan

[`examples/assets/synthetic_scan/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples/assets/synthetic_scan)
holds a small greyscale scan, 80 TIFF slices of 90 × 110 voxels (16-bit), and the exact
labelled image of its grains, `labels.npy`. The scan imitates a dry sand: pores at a grey
level of about 10 000, two light grains (25 000) that touch, a heavy grain (40 000), a
dense inclusion (60 000) and a container wall (15 000, x ≥ 100), with blurred edges and
noise. The histogram shows the grey-level classes of examples 6 and 7.

![Two slices of the synthetic scan and its histogram with the grey-level classes](images/gallery-assets-scan.png)

The grains, their centres, radii and voxel counts are listed in its
[README](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/assets/synthetic_scan/README.md).
The scan is made by
[`make_synthetic_scan.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/make_synthetic_scan.py)
(fixed seed); the [scan tutorial](tutorial-scan.md) uses it on the Scan page of
`pyshape-web`.
