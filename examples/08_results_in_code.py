"""Work with the results in code: values, units, errors, warnings, dict and CSV;
filter particles and compute a size distribution (D10, D50, D90).

Data:     the 14 particles of examples/assets/synthetic (read in place, nothing written)
Needs:    pip install "pyshape-particles[analysis,mesh]"  (manifold3d for the multi-shell particles)
Run:      python examples/08_results_in_code.py
Output:   the parts of one result, the unavailable values of an open surface
          and why, the particles kept by a filter, and D10/D50/D90 of their
          equivalent diameter by number and by volume, in mm
"""
import json
from pathlib import Path

import numpy as np

import pyshape

HERE = Path(__file__).resolve().parent
DATA = HERE / "assets" / "synthetic"

# Analyse the folder without writing any file, to get the results in memory.
batch = pyshape.analyze_folder(DATA, units="mm", output_units="mm", write_csv=False)
results = {item.path.stem: item.result for item in batch.succeeded}

# 1. One AnalysisResult: how it was made, and its Metric records.
result = results["ellipsoid_3_2_1"]
print(result.source_name, "| units:", result.input_units, "->", result.output_units,
      "| axes:", result.axes_method, "| cavities:", result.cavities)
volume = next(m for m in result.metrics if m.key == "volume")
print(f"{volume.label} = {volume.value:.4g} {volume.unit} (group: {volume.group})")
print("values['zingg_SI'] =", round(result.values["zingg_SI"], 4))

# 2. Unavailable values are None, with the reason in `error`; notes about the
#    input are in `warnings`. Here an open surface, which has no volume.
opened = results["open_ellipsoid"]
for metric in opened.metrics:
    if metric.value is None and metric.default_selected:
        print(f"open_ellipsoid {metric.key}: {metric.error}")
print("warning:", opened.warnings[0][:90], "...")

# 3. Everything as a dict (JSON-compatible) or as CSV text. `source_details`
#    says where a particle comes from: empty for a mesh file, the label,
#    class and voxel size for a grain of an image (examples 05 and 06).
record = result.to_dict()
print("to_dict keys:", list(record)[:6], "...", "| JSON:", len(json.dumps(record)), "characters")
print(result.to_csv(keys=["volume", "sphericity_wadell"]))
print("source_details:", result.source_details)

# 4. Filter: closed particles (with a volume) that are nearly convex.
kept = {name: r for name, r in results.items()
        if r.values["volume"] is not None and r.values["convexity"] >= 0.95}
print(f"{len(kept)} of {len(results)} particles kept:", ", ".join(sorted(kept)))

# 5. Size distribution of the kept particles. Equivalent diameter: the
#    diameter of the sphere with the same volume, d = (6 V / pi)^(1/3).
volumes = np.array([r.values["volume"] for r in kept.values()])
diameters = np.sort((6 * volumes / np.pi) ** (1 / 3))
by_number = np.percentile(diameters, [10, 50, 90])
# By volume (as a sieve analysis, by mass): the diameter below which a given
# fraction of the total volume lies, interpolated on the cumulative curve.
weights = np.sort(volumes)  # sorted by diameter, as the diameters
cumulative = (np.cumsum(weights) - weights / 2) / weights.sum()
by_volume = np.interp([0.1, 0.5, 0.9], cumulative, diameters)
for name, values in (("number", by_number), ("volume", by_volume)):
    d10, d50, d90 = values
    print(f"by {name}: D10 = {d10:.3f} mm, D50 = {d50:.3f} mm, D90 = {d90:.3f} mm")
