"""Surface area and surface orientation tensor of an STL file.

Data:     examples/assets/Tetrahedron_ascii.stl (a regular tetrahedron, ASCII STL)
Needs:    pip install pyshape-particles  (NumPy only)
Run:      python examples/stl_area_and_orientation.py
Output:   the number of nodes and faces, the surface area and the indices C, F, E
          of the surface orientation tensor (Orosz et al., 2021)
"""
from pathlib import Path

from pyshape import load_stl, surface_area, surface_orientation_tensor

HERE = Path(__file__).resolve().parent
PARTICLE = HERE / "assets" / "Tetrahedron_ascii.stl"

nodes, faces = load_stl(PARTICLE)
print("STL:", PARTICLE.name)
print("nodes:", nodes.shape, "faces:", faces.shape)

A = surface_area(nodes, faces)
C, F, E, vals, vecs = surface_orientation_tensor(nodes, faces)
print("area:", A)
print("C, F, E:", C, F, E)
