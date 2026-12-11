"""Units and principal dimensions: the same particle measured by every method.

Data:     examples/assets/synthetic/cuboid_4_2_1.stl (a 4 x 2 x 1 box), turned
          by a fixed rotation so that it is not aligned with the x, y, z axes
Needs:    pip install "pyshape-particles[analysis]"  (SciPy, for the minimum boxes)
Run:      python examples/02_units_and_boxes.py
Output:   the volume in mm³ and µm³, then S, I, L for each method:
              pca                1000.0   2000.0   4000.0  µm
              aabb               ...      (larger: the box follows the x, y, z axes)
              inertia_ellipsoid  1291.0   2582.0   5164.0  µm  (sqrt(5/3) x the sides)
              fitted_ellipsoid   n/a: ... (a box has 8 vertices; a fit needs 9)
              geometric_ellipsoid 1337.9   2629.7   5032.5  µm  (fitted to the surface)
"""
from pathlib import Path

import numpy as np

import pyshape

HERE = Path(__file__).resolve().parent
PARTICLE = HERE / "assets" / "synthetic" / "cuboid_4_2_1.stl"

# 1. Read the mesh as arrays: nodes (n x 3 coordinates) and faces (m x 3 vertex
#    indices). Then turn it by 30° about z and 40° about x, as a scanned grain
#    lying in any direction would be.
nodes, faces = pyshape.load_stl(PARTICLE)
a, b = np.radians(30), np.radians(40)
turn_z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
turn_x = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
nodes = nodes @ (turn_x @ turn_z).T

# 2. Units. `units` is the unit of the coordinates (here millimetres);
#    `output_units` the unit of the results. units="as-is" (the default)
#    leaves the numbers as they are, without a unit.
for output_units in ("mm", "um"):
    result = pyshape.analyze_mesh(nodes, faces, units="mm", output_units=output_units)
    volume = next(m for m in result.metrics if m.key == "volume")
    print(f"Volume: {volume.value:g} {volume.unit}")

# 3. Principal dimensions S <= I <= L by every method (`axes`). Boxes give the
#    extent of the particle; ellipsoids describe how its material (inertia)
#    or its surface (fit) is spread, so they differ from boxes by a factor
#    that depends on the shape. State the method together with the results.
print(f"\n{'method':18s} {'S':>8s} {'I':>8s} {'L':>8s}   Zingg S/I, I/L")
for axes in pyshape.AXES_METHODS:
    result = pyshape.analyze_mesh(nodes, faces, units="mm", output_units="um", axes=axes)
    v = result.values
    if v["axis_S"] is None:  # e.g. too few vertices to fit an ellipsoid
        error = next(m.error for m in result.metrics if m.key == "axis_S")
        print(f"{axes:18s} n/a: {error}")
        continue
    print(f"{axes:18s} {v['axis_S']:8.1f} {v['axis_I']:8.1f} {v['axis_L']:8.1f} µm"
          f"   {v['zingg_SI']:.3f}, {v['zingg_IL']:.3f}")

# The PCA and minimum boxes find the true 1 x 2 x 4 mm. The axis-aligned box
# (aabb) does not, because the particle is turned. The inertia-equivalent
# ellipsoid of a box has axes sqrt(5/3) times its sides, with the same ratios.
