"""Shared coating choices without loading the geometry engine."""

BASIC_COATING_SHAPES = ("Cylinder", "Cone", "Rectangular Prism", "Sphere", "Cube", "Pyramid")
COATING_SHAPES = (*BASIC_COATING_SHAPES, "STL")
MAX_COATING_TRIANGLES = 1_000_000
