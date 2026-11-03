"""Validate native modifier dimensions before loading the CAD kernel."""

from math import isfinite

from services.cad_modifier_constants import (
    CAD_BOUNDARIES, CAD_BOUNDARY_NOTICE, CAD_DIMENSION_KEYS, CAD_DIMENSION_NOTICE,
    CAD_LAYER_PARAMETER_NOTICE, CAD_SANDWICH_PARAMETER_NOTICE,
)
from services.model_value_validator import normalized_boundary_layer_sides
from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index


def cad_parameter_problem(values):
    """Report invalid geometry parameters without allocating native geometry."""
    dimensions = tuple(float(values.get(key, 0)) for key in (*CAD_DIMENSION_KEYS, "cell"))
    if any(not isfinite(value) or value <= 0 for value in dimensions):
        return CAD_DIMENSION_NOTICE
    boundary = values.get("boundary")
    if boundary not in CAD_BOUNDARIES:
        return CAD_BOUNDARY_NOTICE
    radius = float(values.get("radius", 0))
    relevant = dimensions[:3] if boundary == "Spherical" else dimensions[:2]
    if boundary != "Cuboid" and (not isfinite(radius) or radius < 0 or radius * 2 > min(relevant)):
        return CAD_BOUNDARY_NOTICE
    return _sandwich_problem(values, dimensions) or _layer_problem(values)


def _sandwich_problem(values, dimensions):
    if not values.get("sandwich_enabled"):
        return None
    thickness = float(values.get("sandwich_thickness", 0))
    rounding = float(values.get("sandwich_rounding_mm", 0))
    axis = sandwich_axis_index(normalized_sandwich_axis(values))
    if not isfinite(thickness) or not 0 < thickness <= dimensions[axis]:
        return CAD_SANDWICH_PARAMETER_NOTICE
    if not isfinite(rounding) or rounding < 0:
        return CAD_SANDWICH_PARAMETER_NOTICE
    from services.sandwich_dimensions import panel_dimension_problem
    return panel_dimension_problem(dimensions, values, normalized_sandwich_axis(values))


def _layer_problem(values):
    if not values.get("boundary_layers_enabled"):
        return None
    thickness = float(values.get("boundary_layer_thickness", 0))
    sides = normalized_boundary_layer_sides(values, values["boundary"])
    direction = str(values.get("boundary_layer_direction", "Outward")).lower()
    if not isfinite(thickness) or thickness <= 0 or not any(sides.values()) or direction not in ("inward", "outward"):
        return CAD_LAYER_PARAMETER_NOTICE
    return None
