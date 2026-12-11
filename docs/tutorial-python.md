# Tutorial: a Python workflow

This tutorial does in code what the [browser tutorial](tutorial-particles.md) does on the
pages: one particle, then a folder of particles, then a table and two plots. Every block
below runs as it is, in this order, in a folder that holds:

- `particle.stl`: a closed ellipsoid with semi-axes 3, 2 and 1, in millimetres
  (`ellipsoid_3_2_1.stl` of
  [`examples/assets/synthetic/`](https://github.com/DeustoFoam/pySHAPE/tree/main/examples/assets/synthetic));
- `particles/`: three particles of the same folder, `ellipsoid_3_2_1.stl`,
  `rough_particle.stl` and `sphere.stl`.

The printed values are those of these files. You need the `analysis` extra (SciPy) for the
minimum-volume box, the geometric ellipsoid fit and the convex hull, and matplotlib for
the plots, which pySHAPE does not install:

```bash
python -m pip install matplotlib   # pySHAPE with its extras: see Installation
```

## One particle

### 1. Analyse the file

```python
from pyshape import analyze_file

result = analyze_file("particle.stl", units="mm", output_units="mm")
print(result.source_name, "read by", result.reader)
print(result.values["volume"], "mm³")
```

```text
particle.stl read by builtin-stl
25.07843372828183 mm³
```

An STL file has no unit, so `units` says what its coordinates are. `output_units` is the
unit of the results; the default is metres, so without it the volume above would be
`2.5e-08` (m³). With `units="as-is"` (the default) the numbers are left as they are,
without a unit. See [Units](settings.md#units).

`analyze_file` reads every format of [Input formats](formats.md). It starts no window and
no server, and writes no file.

### 2. Read the results

`result.values` maps each result key to its value. The keys are listed in
[Result keys](result-keys.md). `result.metrics` holds the same results as `Metric`
records, with a label, a unit and the group they belong to:

```python
for metric in result.metrics:
    if metric.default_selected:
        print(f"{metric.label:45s} {metric.text:>10s} {metric.unit}")
```

```text
Surface area                                     48.8236 mm²
Volume (mesh)                                    25.0784 mm³
Sphericity (Wadell)                             0.848635
Convexity (V / V_convex_hull)                          1
Compactness C (surface orientation tensor)      0.171854
Flakiness F (surface orientation tensor)        0.658804
Elongation E (surface orientation tensor)       0.169342
Short axis S (PCA)                                     2 mm
Intermediate axis I (PCA)                              4 mm
Long axis L (PCA)                                      6 mm
Sphericity (Krumbein)                           0.605707
Flatness (Potticary et al.)                     0.333333
Elongation (Potticary et al.)                   0.166667
Flatness (Kong & Fonseca)                            0.5
Elongation (Kong & Fonseca)                     0.333333
Flatness (Angelidakis et al.)                   0.321429
Elongation (Angelidakis et al.)                 0.178571
Zingg ratio S/I                                      0.5
Zingg ratio I/L                                 0.666667
```

There are always 35 results, in the same order; `default_selected` marks the standard
selection, the one written to CSV files. `metric.text` is the value as text, or the
reason why it is unavailable (step 4).

### 3. Choose how S, I and L are measured

The short, intermediate and long dimensions S ≤ I ≤ L, and every index computed from them
(Krumbein sphericity, flatness, elongation, the Zingg ratios, the form class), depend on
how they are measured: `axes` chooses the method. The default is the PCA-aligned box.

```python
for axes in ("pca", "min_volume", "aabb", "inertia_ellipsoid", "geometric_ellipsoid"):
    r = analyze_file("particle.stl", units="mm", output_units="mm", axes=axes)
    v = r.values
    print(f"{axes:20s} S {v['axis_S']:.3f}  I {v['axis_I']:.3f}  L {v['axis_L']:.3f}"
          f"  {r.form_class}")
```

```text
pca                  S 2.000  I 4.000  L 6.000  flat
min_volume           S 2.000  I 3.998  L 5.998  flat
aabb                 S 3.603  I 4.319  L 4.931  compact
inertia_ellipsoid    S 1.999  I 3.997  L 5.996  flat
geometric_ellipsoid  S 1.998  I 3.996  L 5.995  flat
```

For this ellipsoid the boxes and the ellipsoids agree, because the box around an
ellipsoid has its full axes as edges. The box aligned with the x, y and z axes (`aabb`)
does not: the particle in the file is turned, and that box follows the coordinate axes,
not the particle. For an irregular particle the methods differ more; the
[settings guide](settings.md#principal-dimensions-axes) says which one to choose, and the
[Descriptor guide](descriptors.md) shows how they differ. Compare particles only with
results of the same method; `result.axes_method` records it.

### 4. Unavailable values and their reasons

A value that cannot be computed is `None`, never a number, and its metric says why:

```python
for metric in result.metrics:
    if metric.value is None:
        print(metric.key, "->", metric.error)
```

```text
n_cavities -> cavities are filled with cavities='fill'
cavity_volume -> cavities are filled with cavities='fill'
porosity -> cavities are filled with cavities='fill'
```

These three are computed only when nested shells are kept as cavities (step 9). An open
surface has no volume. To see it, remove 200 triangles from the ellipsoid and analyse
the arrays with `analyze_mesh`:

```python
from pyshape import analyze_mesh, load_stl

nodes, faces = load_stl("particle.stl")
opened = analyze_mesh(nodes, faces[:-200], units="mm", output_units="mm")
print(opened.warnings[0][:60], "...")
print("surface area:", round(opened.values["surface_area"], 3))
print("volume:", opened.values["volume"])
print("why:", next(m.error for m in opened.metrics if m.key == "volume"))
```

```text
Open surface: 48 boundary edges. No boundary vertex lies wit ...
surface area: 47.578
volume: None
why: volume requires a closed, manifold triangle mesh
```

Notes about the input, such as an open surface, are in `result.warnings`. The
[Open meshes](open-meshes.md) guide lists which results an open mesh still has.

### 5. Save the result

```python
import json

record = result.to_dict()  # JSON-compatible: None for unavailable values
with open("particle.json", "w", encoding="utf-8") as stream:
    json.dump(record, stream, allow_nan=False, indent=1)

print(result.to_csv(keys=["volume", "sphericity_wadell", "axis_S", "axis_I", "axis_L"]))
result.write_csv("particle_SHAPE.csv")  # the standard selection
```

```text
parameter,value,unit
source_file,particle.stl,
reader,builtin-stl,
input_units,mm,
output_units,mm,
axes_method,pca,
cavities,fill,
pyshape_version,0.4.0,
form_classification,angelidakis,
form_class,flat,
volume,25.07843372828183,mm^3
sphericity_wadell,0.84863504332752,
axis_S,1.9999999297833229,mm
axis_I,3.99999993375973,mm
axis_L,6.000000069875885,mm
```

The CSV is a `parameter,value,unit` table. Its first rows say how it was made: the file,
the reader, the units, the method of S, I, L, the treatment of cavities and the pySHAPE
version, so that a CSV read alone says where its numbers come from. Units in CSV files are
plain text (`mm^3`); `metric.unit_ascii` gives the same form in code.

## A folder of particles

### 6. Analyse the folder

`analyze_folder` analyses every particle file in a folder with the same settings. It
writes one CSV next to each file and, with `summary=True`, `pyshape_summary.csv` with
one row per particle:

```python
from pyshape import analyze_folder


def report(done, total, item):
    print(f"[{done}/{total}] {item.path.name}: {'ok' if item.ok else item.error}")


batch = analyze_folder("particles", units="mm", output_units="mm", axes="min_volume",
                       summary=True, progress=report)
print(len(batch.succeeded), "analysed,", len(batch.failed), "failed")
print("summary:", batch.summary_path.name)
```

```text
[1/3] ellipsoid_3_2_1.stl: ok
[2/3] rough_particle.stl: ok
[3/3] sphere.stl: ok
3 analysed, 0 failed
summary: pyshape_summary.csv
```

A file that cannot be read or analysed is reported in its item (`item.error`) and does
not stop the others. `write_csv=False, summary=False` keeps the results in memory only.
`workers=N` analyses N files at once in separate processes; on Windows and macOS the call
must then be under `if __name__ == "__main__":` (see
[Batch analysis of a folder](analysis.md#batch-analysis-of-a-folder)). The same from the
command line is `pyshape-batch particles --units mm --output-units mm --axes min_volume`
([Command-line tools](cli.md)).

### 7. Collect a table

Each `item.result` is the same `AnalysisResult` as in step 1, so a table is a list of
rows, one per particle. It needs no other package:

```python
import csv

columns = ["volume", "sphericity_wadell", "convexity", "zingg_SI", "zingg_IL"]
rows = []
for item in batch.succeeded:
    row = {"particle": item.path.stem, "form_class": item.result.form_class}
    row.update({key: item.result.values[key] for key in columns})
    rows.append(row)

with open("table.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

print(f"{'particle':16s} {'class':10s} {'volume':>8s} {'Wadell':>7s} {'convex':>7s}"
      f" {'S/I':>6s} {'I/L':>6s}")
for row in rows:
    print(f"{row['particle']:16s} {row['form_class']:10s} {row['volume']:8.3f}"
          f" {row['sphericity_wadell']:7.3f} {row['convexity']:7.3f}"
          f" {row['zingg_SI']:6.3f} {row['zingg_IL']:6.3f}")
```

```text
particle         class        volume  Wadell  convex    S/I    I/L
ellipsoid_3_2_1  flat         25.078   0.849   1.000  0.500  0.667
rough_particle   elongated     4.790   0.899   0.994  0.737  0.590
sphere           compact       4.180   1.000   1.000  1.000  1.000
```

An unavailable value is `None` in a row and an empty cell in the CSV; check for `None`
before formatting or computing with it. The summary written in step 6 holds the same
values, with the unit in each column name (`volume [mm^3]`). pandas is not needed and not
installed by pySHAPE; if you have it, `pandas.read_csv(batch.summary_path)` reads the
summary as it is.

### 8. Plot a Zingg diagram and a histogram

<!-- snippet: skip (needs matplotlib, which pySHAPE does not install) -->
```python
import matplotlib

matplotlib.use("Agg")  # no window; remove it to show the figure
import matplotlib.pyplot as plt

colours = {"compact": "tab:blue", "flat": "tab:orange",
           "elongated": "tab:green", "bladed": "tab:red"}
fig, (zingg, hist) = plt.subplots(1, 2, figsize=(9, 4))

for name, colour in colours.items():
    members = [row for row in rows if row["form_class"] == name]
    zingg.scatter([row["zingg_SI"] for row in members], [row["zingg_IL"] for row in members],
                  color=colour, label=name, clip_on=False)
for row in rows:
    zingg.annotate(row["particle"], (row["zingg_SI"], row["zingg_IL"]),
                   textcoords="offset points", xytext=(-5, -12), ha="right", fontsize=8)
zingg.axvline(2 / 3, color="grey", linewidth=0.8)  # Zingg's (1935) boundaries
zingg.axhline(2 / 3, color="grey", linewidth=0.8)
zingg.set(xlim=(0, 1), ylim=(0, 1), xlabel="S/I", ylabel="I/L", title="Zingg diagram")
zingg.set_aspect("equal")
zingg.legend(loc="lower left", fontsize=8)

hist.hist([row["sphericity_wadell"] for row in rows], bins=10, range=(0.5, 1),
          edgecolor="white")
hist.set(xlabel="Wadell sphericity", ylabel="particles", title="Histogram")

fig.tight_layout()
fig.savefig("particles.png", dpi=100)
```

![A Zingg diagram of the three particles, coloured by form class, and a histogram of their Wadell sphericity](images/tutorial-python-plots.png)

The grey lines are Zingg's boundaries at 2/3; the colours are the form classes of the
default scheme (step 9), whose boundaries are curves. The Batch page of `pyshape-web`
draws the same diagram with both schemes.

## Settings in brief

### 9. Form classes

`result.form_class` is the class of the particle on the Zingg diagram: `flat`,
`compact`, `bladed` or `elongated`. By default the classes are those of Angelidakis et
al. (2022); `classification="zingg"` uses Zingg's (1935) boundaries at S/I = 2/3 and
I/L = 2/3 instead. `pyshape.form.form_class` gives the class of any S, I and L:

```python
from pyshape.form import form_class

zingg_result = analyze_file("particle.stl", units="mm", classification="zingg")
print(result.form_class, "(angelidakis),", zingg_result.form_class, "(zingg)")
print(form_class(1, 2, 4), form_class(1, 1.1, 1.2), form_class(1, 1.1, 4))
```

```text
flat (angelidakis), bladed (zingg)
bladed compact elongated
```

Its S/I of 0.5 makes the ellipsoid flat in both schemes. Its I/L is 2/3 to within the
precision of the mesh (0.66666665 with these PCA axes): on Zingg's boundary, just below
it, so Zingg's scheme also finds it elongated, and flat and elongated is bladed.
A particle near a boundary can change class with a small change of S, I or L, e.g. with
another `axes` method. The second line gives the classes of a 1 × 2 × 4 box (bladed), a
nearly equant particle (compact) and a long rod (elongated).
See [Form classes](settings.md#form-classes-classification).

### 10. Cavities and the convex hull

By default every closed shell is solid (`cavities="fill"`), as the spheres of a clump.
With `cavities="keep"` a shell inside another is a cavity: the mass properties are those
of the material, the form that of the outer surface, and the number of cavities, their
volume and the porosity are computed. `convex_hull=True` analyses the convex hull of the
particle instead of the particle:

```python
kept = analyze_file("particle.stl", units="mm", output_units="mm", cavities="keep")
print("cavities:", kept.values["n_cavities"], " porosity:", kept.values["porosity"])

rough = analyze_file("particles/rough_particle.stl", units="mm", output_units="mm")
hull = analyze_file("particles/rough_particle.stl", units="mm", output_units="mm",
                    convex_hull=True)
for key in ("volume", "surface_area", "sphericity_wadell", "convexity"):
    print(f"{key:18s} {rough.values[key]:9.4f} {hull.values[key]:9.4f}")
```

```text
cavities: 0  porosity: 0.0
volume                4.7896    4.8182
surface_area         15.2764   15.2969
sphericity_wadell     0.8995    0.9019
convexity             0.9941    1.0000
```

The ellipsoid has one shell, so no cavity. The hull of the rough particle is a little
larger and smoother, and its convexity is 1 by definition. When to use each option is in
[Several shells](settings.md#several-shells-cavities) and
[The convex hull](settings.md#the-convex-hull-convex_hull); a particle with a real cavity
is in
[`examples/04_cavities_and_convex_hull.py`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/04_cavities_and_convex_hull.py).
Smoothing of terraced meshes (`smoothing=N`) and mesh reduction (`decimate=N`) are the
other options of `analyze_file` and `analyze_folder`; see
[Choosing the settings](settings.md).

## Next

- [Analysing particles](analysis.md): everything `analyze_file` and `analyze_folder` do.
- [`examples/`](https://github.com/DeustoFoam/pySHAPE/blob/main/examples/README.md):
  eight commented scripts, from one particle to a segmented scan; `08_results_in_code.py`
  filters particles and computes D10, D50 and D90.
- [Python API](python-api.md): every public function and class.
