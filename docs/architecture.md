# Architecture

pySHAPE is a Python package, `pyshape/`, with one required dependency (NumPy). Everything
else is an optional extra (see [installation](../README.md#requirements-and-installation)).
Every interface (the Python library, the command-line tools and the browser interface) calls
the same headless core, `pyshape.analysis`, so that they give the same numbers.

## Layers

```mermaid
flowchart TB
    subgraph clients["Interfaces"]
        direction LR
        lib["Python library<br/>analyze_file, analyze_mesh"]
        batch["pyshape-batch"]
        repair["pyshape-repair"]
        vox["pyshape-voxel"]
        web["pyshape-web<br/>browser + HTTP API"]
    end
    subgraph core["Core (NumPy only)"]
        direction LR
        inp["Input<br/>io, readers"] --> prep["Preparation<br/>preprocess"] --> ana["Analysis<br/>analysis"] --> out["Output<br/>export"]
    end
    subgraph maths["Computation"]
        direction LR
        geo["geometry"] ~~~ bnd["bounding"] ~~~ ell["ellipsoid"] ~~~ frm["form"]
    end
    clients --> core
    ana --> maths
```

## From a file to a result

```mermaid
flowchart LR
    f["Particle file"] --> r{"Format"}
    r -->|"STL"| stl["built-in parser<br/>io.load_stl"]
    r -->|"OBJ, PLY, OFF,<br/>GLB, 3MF, DAE"| tm["trimesh<br/>(extra: mesh)"]
    r -->|"Gmsh, Abaqus,<br/>TetGen, medit"| tet["readers.tetra_boundary"]
    r -->|".xyz, .pts"| pc["readers.point_cloud_surface<br/>(convex hull)"]
    stl --> m["triangle mesh<br/>nodes, faces"]
    tm --> m
    tet --> m
    pc --> m
    m --> p["preprocess.prepare_solid<br/>validate, orient closed shells,<br/>solid union, cavities"]
    p --> sm["smoothing.taubin_smooth<br/>(optional, smoothing=N)"]
    sm --> a["analysis.analyze_mesh"]
    a --> res["AnalysisResult<br/>metrics, warnings, units"]
    res --> csv["export: CSV"]
    res --> json["web: JSON"]
    res --> py["Python objects"]
```

`analyze_mesh` computes, in this order: the mesh properties (`geometry`: area, volume, centroid,
inertia), the principal dimensions S, I, L from the box or ellipsoid chosen with `axes`
(`bounding`, `ellipsoid`), the surface-based form (`form`: Wadell sphericity, convexity, the
orientation tensor), and the form from S, I, L (Krumbein, Zingg, flatness and elongation).
Each value is a `Metric` with a key, a label, a value, a unit and a group, collected in an
`AnalysisResult`. The [result keys](result-keys.md) page lists every key. The roughness
parameters (`roughness`) are separate functions of a height map and are not part of
`analyze_mesh`.

## From a scan to grains

```mermaid
flowchart LR
    s["Folder of TIFF slices,<br/>multi-page TIFF or .npy"] --> v["voxel.VolumeSource<br/>(read lazily)"]
    v --> g["segment.segment_volume<br/>smoothing, classes, noise rule,<br/>watershed"]
    l["Labelled image"] --> lb["voxel.load_labels"]
    g --> lab["label image"]
    lb --> lab
    lab --> mesh{"meshing"}
    mesh -->|"mask (default),<br/>blur"| mm["voxel.mesh_label<br/>marching cubes of the mask"]
    mesh -->|"grey"| mg["voxel.mesh_grey<br/>marching cubes of the grey values<br/>at the grain's surface level"]
    v -.->|"grey values"| mg
    mm --> am["analysis.analyze_mesh<br/>(optional Taubin smoothing)"]
    mg --> am
    am --> gr["GrainResult per grain"]
    gr --> o["CSV, STL export,<br/>Scan page"]
```

Segmentation and meshing work in blocks, so that a scan larger than the memory of the computer
can be processed; see [scans.md](scans.md).

## Modules

| Module | Role |
| --- | --- |
| `__init__.py` | Public API (`__all__`) and the single-source `__version__`. |
| `analysis.py` | The headless core: `analyze_mesh`, `analyze_file`, the result records (`AnalysisResult`, `Metric`). |
| `io.py` | Mesh loading: built-in ASCII/binary STL parser; other formats through trimesh. |
| `readers.py` | Built-in readers of tetrahedral meshes and point clouds. |
| `smoothing.py` | Taubin smoothing of a mesh (`taubin_smooth`, NumPy only), applied before the analysis when `smoothing=N`; exported STL files are not smoothed. |
| `simplify.py` | Mesh reduction by quadric edge collapse in NumPy (`simplify_mesh`), applied before the analysis when `decimate=N`, after any smoothing; exact correction of volume, centroid and inertia by a small normal displacement (`match_properties`, `mesh_moments`). |
| `preprocess.py` | `validate_mesh`, `prepare_mesh`, `prepare_solid`: orientation of closed shells, solid union, cavities. |
| `geometry.py` | Area, volume, centroid and inertia tensor from the closed surface. |
| `bounding.py` | Boxes (PCA, minimum volume, surface area or edge sum, axis-aligned) and the minimal bounding sphere. |
| `ellipsoid.py` | S, I, L from an equivalent ellipsoid (inertia-equivalent or fitted). |
| `form.py` | Form indices, the surface orientation tensor, the Zingg classes. |
| `roughness.py` | Roughness parameters from height maps. |
| `export.py` | CSV output shared by all clients. |
| `batch.py` | `analyze_folder` and `pyshape-batch`. |
| `repair.py` | Diagnosis of open meshes and `pyshape-repair`. |
| `voxel.py` | 3D images: `VolumeSource`, `load_labels`, `mesh_label`, `analyze_labels`, `pyshape-voxel`; meshing of each grain from its mask (`mesh_label`) or from the scan's grey values (`mesh_grey`). |
| `segment.py` | Greyscale segmentation: `GreyClass`, `segment_volume`. |
| `descriptors.py` | The help text of every result key, control and axes method, served at `GET /api/descriptors`. |
| `web.py`, `web_scan.py`, `web_simplify.py`, `static/` | The FastAPI server `pyshape-web`: the browser pages (Single particle, Batch, Scan, Simplify), the HTTP API, the scan jobs and `POST /api/simplify`. |

A complete list of the public functions, with their signatures, is in the
[Python API](python-api.md).

## Repository layout

The folders of the repository, outside the package:

| Path | Content |
| --- | --- |
| `examples/` | Runnable scripts (see [development.md](development.md)) and `examples/assets/`, with a fixed collection of synthetic particles (`synthetic/`, made by `make_synthetic_assets.py`) and a small synthetic scan (`synthetic_scan/`). |
| `tests/` | The pytest suite. |
| `tools/` | `audit.py` and `baseline/` (audit of functions and results against a recorded baseline, see [audit.md](audit.md)); `make_reference.py` (the generated reference pages); `capture_screenshots.py` (the pictures of the browser pages in `docs/images/`, and those of the [scan tutorial](tutorial-scan.md) with the values it quotes); `portable/` (the portable Windows archive). |
| `validation/` | Verification against exact solutions and against the original SHAPE. |
| `docs/` | This documentation. |
| `pyproject.toml`, `requirements.txt` | Package metadata and optional dependency groups; installation of every extra. |
