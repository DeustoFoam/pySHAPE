"""Analyse a folder of particles and read the summary table back.

Data:     eight particles of examples/assets/synthetic, copied into the output
          folder first, because the analysis writes its CSV files next to them
Needs:    pip install "pyshape-particles[analysis]"  (pandas is used if installed, not needed)
Run:      python examples/03_batch_folder.py
Output:   one progress line per file, then a table such as
              file                         volume [mm^3]    Wadell  convexity
              cuboid_4_2_1.stl                     8.000     0.691     1.000
              open_ellipsoid.stl                     n/a       n/a       n/a
          and in examples/output/03_batch_folder/particles: one CSV per
          particle and pyshape_summary.csv (one row per particle)
"""
import csv
import shutil
from pathlib import Path

import pyshape

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "assets" / "synthetic"
OUTPUT = HERE / "output" / "03_batch_folder"
NAMES = ["sphere", "ellipsoid_3_2_1", "cuboid_4_2_1", "cube_subdivided",
         "regular_tetrahedron", "torus_3_1", "rough_particle", "open_ellipsoid"]

# 1. Put the particles in a folder of their own (a fresh copy on every run).
folder = OUTPUT / "particles"
shutil.rmtree(folder, ignore_errors=True)
folder.mkdir(parents=True)
for name in NAMES:
    shutil.copy(SOURCE / f"{name}.stl", folder)

# 2. Analyse every mesh file in the folder with the same settings. A file that
#    cannot be analysed is reported in its item and does not stop the others.
def report(done, total, item):
    print(f"[{done}/{total}] {item.path.name}: {'ok' if item.ok else item.error}")

batch = pyshape.analyze_folder(folder, units="mm", output_units="mm",
                               summary=True, progress=report)
print(f"{len(batch.succeeded)} analysed, {len(batch.failed)} failed; "
      f"summary in {batch.summary_path}")

# 3. Read the summary with the csv module: one row per particle, one column per
#    result, with the unit in the column name. Unavailable values are empty
#    (here the volume of the open ellipsoid, whose surface is not closed).
with batch.summary_path.open(encoding="utf-8", newline="") as stream:
    rows = list(csv.DictReader(stream))

def number(text):
    return f"{float(text):10.3f}" if text else f"{'n/a':>10s}"

print(f"\n{'file':28s} {'volume [mm^3]':>13s} {'Wadell':>9s} {'convexity':>10s}")
for row in rows:
    print(f"{row['source_file']:28s} {number(row['volume [mm^3]']):>13s}"
          f"{number(row['sphericity_wadell'])}{number(row['convexity'])}")

# 4. The same file in pandas, if it is installed: one line gives statistics.
try:
    import pandas as pd
except ImportError:
    pass
else:
    table = pd.read_csv(batch.summary_path)
    print("\n", table[["sphericity_wadell", "convexity"]].describe().round(3))
