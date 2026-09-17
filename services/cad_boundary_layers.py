"""Construct native boundary shells with the shared side-selection semantics."""

from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
from OCP.gp import gp_Pnt

from services.cad_boundary_geometry import boundary_radius, cad_boundary, cad_box, cad_cylinder, cad_dimensions
from services.cad_geometry_operations import subtract_solids
from services.cad_modifier_constants import CAD_AXIS_SIDES
from services.model_value_validator import normalized_boundary_layer_sides
from services.production_model_constants import CAD_HALF


def cad_boundary_layer(values):
    """Return the selected inward or outward shell, including fully filled interiors."""
    sides = normalized_boundary_layer_sides(values, values["boundary"])
    outward = values.get("boundary_layer_direction", "Outward").lower() == "outward"
    delta = float(values["boundary_layer_thickness"]) * (1 if outward else -1)
    original, adjusted = cad_boundary(values), _adjusted_boundary(values, sides, delta)
    if adjusted is None:
        return original
    return subtract_solids(adjusted, original) if outward else subtract_solids(original, adjusted)


def _adjusted_boundary(values, sides, delta):
    if values["boundary"] == "Cuboid":
        return _box_shell_boundary(values, sides, delta)
    dimensions, radius = cad_dimensions(values), boundary_radius(values)
    center = tuple(length * CAD_HALF for length in dimensions)
    if values["boundary"] == "Spherical":
        radius += delta
        return BRepPrimAPI_MakeSphere(gp_Pnt(*center), radius).Shape() if radius > 0 else None
    radius += delta if sides["radial"] else 0
    lower = -delta if sides["zmin"] else 0.
    upper = dimensions[2] + (delta if sides["zmax"] else 0.)
    return cad_cylinder((*center[:2], lower), radius, upper - lower) if radius > 0 and upper > lower else None


def _box_shell_boundary(values, sides, delta):
    lower = tuple(-delta if sides[pair[0]] else 0. for pair in CAD_AXIS_SIDES)
    upper = tuple(length + (delta if sides[pair[1]] else 0.)
                  for length, pair in zip(cad_dimensions(values), CAD_AXIS_SIDES))
    dimensions = tuple(high - low for low, high in zip(lower, upper))
    return cad_box(lower, dimensions) if min(dimensions) > 0 else None

