# Optional HTTP API and HTML GUI

```bash
pyshape-web          # needs the web extra (see Installation)
# Equivalent:
python -m pyshape.web
```

The server listens on 127.0.0.1 (this computer only) and opens
<http://127.0.0.1:8000> in the browser when it is ready; the start-up message
gives the address, how to stop the server, and the command that starts it again
(`python -m pyshape.web` when `pyshape-web` is not on PATH). Options:

- `--port N`: listen on port N. Without it, port 8000 is used, or the first free
  port after it when 8000 is taken (the message says which); a port given with
  `--port` that is in use stops the start with a message instead.
- `--no-browser`: do not open the browser (e.g. on a server, or when calling the
  HTTP API from another program). Without a graphical session on Linux the
  browser is not opened either.
- `--host`: the address to listen on (default `127.0.0.1`).
- `--work-dir`: the folder of the Scan page's temporary files (see [scans.md](scans.md)).

The pages share one layout: the settings on the
left, then (beside them) the preview, if any, and a **Results** section with
the download button in its heading and the results in tabs (Table first). The
**Scan (µCT)** page is described in [scans.md](scans.md#from-ct-to-pyshape-scans-and-labelled-images).
On every page the settings are grouped in the order of the work: the input
(file or folder, input units), the surface (nested shells; on the Scan page the
segmentation and the meshing, with the nested shells in its step 7 Analysis),
the measurement (principal dimensions, form classes) and the output (output
units, CSV files). Settings that are rarely changed, the Taubin smoothing of the
mesh, the reduction of dense meshes to a number of faces (0: off; volume,
centroid and inertia kept; the other settings are on the Simplify page) and
analysing the convex hull instead of the particle, are under a
collapsed **More options**. The other three pages:

- **Single particle** (`/`): upload a mesh file, choose the input units, the
  treatment of nested shells, the Taubin smoothing of the mesh (0 passes by
  default; the preview then shows the smoothed surface), the principal-dimensions
  method, the form classes and the output units, view grouped results with the particle's form class,
  select descriptors, and download CSV. The **Zingg** tab places the particle
  on the Zingg diagram with the classes of both schemes (Angelidakis et al.
  2022 tinted, Zingg 1935 dashed) and can be saved as a PNG image. The interactive
  mesh preview supports grab-and-turn dragging (the surface under the pointer
  follows it), zoom, an XYZ triad, auto-rotation and an opacity control
  (5–100 %, default 20 %). Each triangle is coloured by the side facing the
  viewer: light blue outside, darker blue inside; cavity walls are orange.
  The axes are depth-sorted with the triangles, so the translucent surface
  veils the parts inside or behind the particle.
  For large meshes only the preview is sampled (at most 5000 triangles);
  analysis always uses the full mesh. For a point cloud (`.xyz`, `.pts`) the
  points are drawn as dots inside the triangles of their convex hull (at most
  20,000 points are shown).
- **Batch** (`/batch`): choose a folder (optionally with subfolders) or several
  mesh files and analyse them all with the same settings (units, nested
  shells, Taubin smoothing, principal dimensions, form classes). A table shows the
  status of each file. Failed files are reported and skipped. Download each
  CSV from the table, or a zip with the chosen CSV files (summary only by
  default; one CSV per particle named after its mesh file, files with the same
  name in different formats getting `_1`, `_2`, ...; or both) and
  `pyshape_settings.txt`. The page analyses one file after another; to use
  several cores, or to write the files straight into the folder, use
  `pyshape-batch` instead. Once the files are analysed, the **Histograms** tab
  shows the distribution of any result (equivalent diameter by default; also
  volume, Wadell and Krumbein sphericity, convexity, S, I, L, flatness,
  elongation, ...) with its mean, SD and range, and its cumulative curve with
  D10, D50 and D90, by number or by volume (for the equivalent diameter, a
  particle size distribution as from a sieve analysis). Each particle counts at
  the middle of its own step of the curve, so D50 by number is the median. The
  **Zingg** tab shows the Zingg diagram (S/I across, I/L up, as in Fig. 6 of
  Angelidakis et al., 2022) with the form classes
  Flat, Compact, Bladed and Elongated of the chosen scheme and their counts.
  Every chart can be saved as a PNG image; the Table tab keeps the list of
  files.
- **Simplify** (`/simplify`, issue #48): reduce a folder (optionally with
  subfolders) or several mesh files to a target
  number of faces by quadric edge collapse and compare them with the full
  meshes. **Keep exactly** (volume, centroid, inertia; all three by default)
  corrects the reduced mesh so that it keeps those properties of the full mesh;
  **More options** sets the largest surface error of a collapse (file units).
  Each file is sent to `POST /api/simplify`; the table shows the faces before
  and after and the error of the volume, surface area and S, I, L. Clicking a
  row shows the full and the reduced mesh side by side (they turn together)
  and every result of both with its error. The reduced mesh of a file is
  downloaded as STL, in the units of its file; the zip holds every reduced
  mesh, `simplify_summary.csv`, `simplify_comparison.csv` and
  `pyshape_settings.txt`.

**In-app help.** On every page, hovering over a control or a result shows a
one-line description. The **?** next to a control, or a click on a result's
name, opens its definition, formula, what it depends on (e.g. the bounding box)
and its references. The texts live in `pyshape.descriptors`, keyed by metric
key and control name, and are served as JSON by `GET /api/descriptors`.

**Single particle page**: the preview of the mesh (outside, inside of the surface, cavity walls) and the results table.

![The Single particle page with two overlapping spheres analysed with the minimum-volume box](images/web-single.png)

**Batch page**: one row per file, with a CSV for each and the zip of all results.

![The Batch page after six synthetic particles were analysed](images/web-batch.png)

**Simplify page**: three synthetic particles reduced from 5120 to 500 faces with
volume, centroid and inertia kept; the ellipsoid selected, full and reduced mesh side by side.

![The Simplify page after three synthetic particles were reduced to 500 faces](images/web-simplify.png)

When to reduce a mesh, and what it changes: [Mesh reduction and the Simplify page](simplify.md).

![pySHAPE browser interface showing a generated multi-sphere particle, its solid-union preview, and grouped analysis results](images/web-viewer.png)

*Browser viewer analysing a generated three-sphere demonstration mesh as one
solid particle. The logo, mesh, and screenshot shown here were created for pySHAPE.*

The pages and the HTTP API accept the formats of the library except the text
glTF (`.gltf`), up to 32 MiB per file: STL, the native format, read by
pySHAPE's built-in parser (see [Reading STL files](formats.md#reading-stl-files)), and OBJ, PLY, OFF, GLB, 3MF and DAE, read by trimesh (any case
of the extension). The
reader is chosen by the extension, and every mesh is then
prepared in the same way (orientation of closed shells, solid union or, with
`cavities=keep`, cavities). Each
upload must be one **self-contained file**: `.gltf` is not accepted because it
usually keeps its buffers in separate files (export `.glb`), a `.glb` that
refers to external buffers or images is rejected, and OBJ or DAE
references to materials and textures are not available. Formats other than STL
need trimesh (`pyshape-particles[mesh]`, included in `pyshape-particles[web]`); without it the
server answers 503. 3MF files also need `lxml`, which the `mesh` and `web` extras install. DAE files also need `pycollada` (`pip install pycollada`),
which no pySHAPE extra installs. Uploads use temporary files that are removed after each request; no server-side
analysis sessions are retained. CSV export resubmits and analyses the file.
Browser downloads follow the browser's save/duplicate-filename behaviour rather
than writing alongside a file on the server.

Call it from another application (here on port 8000):

```bash
curl -F "file=@particle.stl" -F "units=mm" \
  http://127.0.0.1:8000/api/analyze

curl -F "file=@particle.stl" -F "units=mm" \
  -F "keys=surface_area,volume" \
  http://127.0.0.1:8000/api/export -o particle_SHAPE.csv
```

- `POST /api/analyze`: multipart `file`, optional `units` (default `as-is`),
  `output_units` (default `m`), `axes` (default `pca`), `cavities` (default
  `fill`), `include_preview` (default `false`) and `include_csv`
  (default `false`) with optional `keys`. Returns the same JSON data
  as the Python result, plus `preview` (with `cavity_triangles` for the
  cavity walls and, for a point cloud, its `points`) and `csv` (the text `/api/export` returns) when requested.
  `reader`, `reader_version` and `warnings` tell which reader loaded the file
  and why a fallback was used.
- `POST /api/export`: multipart `file`, optional `units`, `output_units`,
  `axes`, `cavities` and comma-separated `keys`. Returns CSV.
- `GET /api/health`: readiness response.
- `/docs`: generated interactive API documentation (also under the pySHAPE title of every page, "HTTP API of this server"; the pages' **Documentation** link opens this site, in the version of the installed pySHAPE).
- Invalid data/selection (including an unknown `cavities` value) returns 422, unsupported extensions (including
  `.gltf`, and `.glb` files with external buffers or images) 415, and uploads exceeding the
  file-size limit 413. A missing dependency (trimesh for non-STL formats, or
  the union backend) returns 503.

For ASGI integration use `from pyshape.web import create_app`. The server
binds to loopback by default and is intended for local use. It has no
authentication, deployment-level request-body limits, or resource isolation.
Do not expose it directly to untrusted users; remote deployment needs
appropriate authentication, proxy limits, and workload isolation.
STL uploads are read by pySHAPE's own parser (trimesh only as the fallback
described in [formats.md](formats.md#reading-stl-files)); uploads in the other formats are parsed by trimesh. Some of these formats can refer to other files,
so pySHAPE requires trimesh 5.0 or later, which refuses references outside the
upload's temporary folder (that folder holds only the uploaded file), and
rejects `.gltf` uploads and `.glb` files that refer to external buffers or images before
trimesh reads them. The server still binds to the local host by default, and
the 32 MiB limit is unchanged.
