"""The form functions one at a time, on numbers with known answers.

Needs:    pip install pyshape-particles  (NumPy only)
Run:      python examples/form_metrics_demo.py
"""
import numpy as np

from pyshape import (
    convexity,
    sphericity_wadell,
    sphericity_krumbein,
    surface_orientation_tensor,
    form_functions_1,
    form_functions_2,
)

# Wadell sphericity of unit sphere (V=4/3 pi, A=4 pi) -> 1
V = 4/3 * np.pi
A = 4 * np.pi
print("wadell:", sphericity_wadell(V, A))

# Krumbein sphericity
print("krumbein:", sphericity_krumbein(S=1.0, I=2.0, L=4.0))

# Convexity example
print("convexity:", convexity(2.0, 2.5))

# Orientation tensor for a square in XY plane
nodes = np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0]], float)
faces = np.array([[0,1,2],[0,2,3]], int)
C, F, E, vals, vecs = surface_orientation_tensor(nodes, faces)
print("C,F,E:", C, F, E)

# High-level wrappers
# High-level wrappers, ports of SHAPE's Form_functions_1.m and Form_functions_2.m
# A unit cube: area 6, volume 1, convex (hull volume 1) -> convexity 1, Wadell
# sphericity (36 pi)^(1/3) / 6 = 0.806.
convex, wadell = form_functions_1(surface_area=6.0, volume=1.0, volume_convex_hull=1.0)
print(f"form_functions_1: convexity {convex:.4f}, Wadell sphericity {wadell:.4f}")
names = ("Krumbein sphericity", "flatness (Potticary)", "elongation (Potticary)",
         "flatness (Kong-Fonseca)", "elongation (Kong-Fonseca)", "Zingg S/I", "Zingg I/L")
for name, value in zip(names, form_functions_2(S=1.0, I=2.0, L=4.0)):
    print(f"form_functions_2: {name} {value:.4f}")
