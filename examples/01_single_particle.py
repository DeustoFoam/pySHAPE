"""Analyse one particle: read an STL file, print the main results, save a CSV.

Data:     examples/assets/synthetic/rough_particle.stl (an irregular particle)
Needs:    pip install "pyshape-particles[analysis]"  (SciPy, for the convex hull)
Run:      python examples/01_single_particle.py
Output:   the standard selection of results, by group, with their units, e.g.
              Volume (mesh)                  4.78955  mm³
              Sphericity (Wadell)           0.899485
          and the CSV file examples/output/01_single_particle/rough_particle.csv
"""
from pathlib import Path

import pyshape

HERE = Path(__file__).resolve().parent
PARTICLE = HERE / "assets" / "synthetic" / "rough_particle.stl"
OUTPUT = HERE / "output" / "01_single_particle"  # where the CSV file is written

# 1. Analyse the file. The coordinates in an STL file have no unit: say which
#    unit they are in (here millimetres), and in which unit to report lengths,
#    areas and volumes (default: metres).
result = pyshape.analyze_file(PARTICLE, units="mm", output_units="mm")

print(f"{result.source_name}: read by {result.reader}")
for warning in result.warnings:  # e.g. an open surface; empty for this file
    print("  warning:", warning)

# 2. Print the results, group by group. Each result is a Metric with a stable
#    key, a readable label, a value and its unit. A value that cannot be
#    computed is None, and `metric.error` says why; `metric.text` shows either.
#    `default_selected` marks the standard selection, the one saved in CSVs.
group = None
for metric in result.metrics:
    if not metric.default_selected:
        continue
    if metric.group != group:
        group = metric.group
        print(f"\n{group}")
    print(f"  {metric.label:45s} {metric.text:>12s}  {metric.unit}")

# 3. Look a single value up by its key (the keys are in the CSV and the README).
values = result.values
print(f"\nWadell sphericity: {values['sphericity_wadell']:.3f}")

# 4. Save the standard selection as CSV: one row per result (key, value,
#    unit), after rows that say which file it is and how it was read.
OUTPUT.mkdir(parents=True, exist_ok=True)
csv_path = OUTPUT / "rough_particle.csv"
result.write_csv(csv_path)
print(f"Saved {csv_path}")
