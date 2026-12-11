"""Particles with internal cavities, and the convex hull analysed as a particle.

Data:     examples/assets/synthetic/hollow_sphere.stl (sphere of radius 1 with a
          concentric cavity of radius 0.5) and torus_3_1.stl (a ring)
Needs:    pip install "pyshape-particles[analysis,mesh]"  (manifold3d merges the shells)
Run:      python examples/04_cavities_and_convex_hull.py
Output:   the hollow sphere with cavities="fill" (a solid sphere, volume 4.15;
          exact 4.19, the mesh has flat facets) and "keep" (volume 3.63, one
          cavity, porosity 0.125), then the torus and its convex hull
          (convexity 0.651 and 1)
"""
from pathlib import Path

import pyshape

HERE = Path(__file__).resolve().parent
DATA = HERE / "assets" / "synthetic"
SHOW = ["volume", "surface_area", "n_cavities", "cavity_volume", "porosity",
        "sphericity_wadell", "convexity"]


def show(title, result):
    """Print some results; the unavailable ones with the reason."""
    print(title)
    by_key = {metric.key: metric for metric in result.metrics}
    for key in SHOW:
        print(f"  {key:18s} {by_key[key].text}")


# 1. Nested closed shells. By default (cavities="fill") every closed shell is
#    solid, as the spheres of a multi-sphere clump: the inner sphere is merged
#    into the outer one, and the particle is a full sphere.
hollow = DATA / "hollow_sphere.stl"
show("hollow_sphere, cavities='fill'", pyshape.analyze_file(hollow))

# 2. With cavities="keep", a shell inside another is a cavity (and a shell
#    inside a cavity is solid again). Volume, centroid and inertia are those
#    of the material; the form (sphericity, convexity, boxes) is that of the
#    outer surface; porosity = cavity volume / volume inside the outer surface.
show("\nhollow_sphere, cavities='keep'", pyshape.analyze_file(hollow, cavities="keep"))

# 3. The convex hull. With convex_hull=True every result refers to the convex
#    hull of the particle instead (its convexity is 1). Comparing the two
#    shows how much the concavities change each result.
torus = DATA / "torus_3_1.stl"
particle = pyshape.analyze_file(torus)
hull = pyshape.analyze_file(torus, convex_hull=True)
print("\ntorus_3_1: particle vs its convex hull")
for key in ("volume", "surface_area", "sphericity_wadell", "convexity"):
    print(f"  {key:18s} {particle.values[key]:8.3f} {hull.values[key]:8.3f}")
