"""Outward native sandwich panels using the shared axis convention."""

from services.cad_boundary_geometry import cad_box, cad_cylinder, cad_dimensions
from services.production_model_constants import CAD_HALF
from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index


def cad_sandwich_panels(values):
    """Build two panels outside the unshifted core; preserve the selected footprint."""
    if not values.get("sandwich_enabled"):
        return []
    axis = sandwich_axis_index(normalized_sandwich_axis(values))
    thickness = float(values["sandwich_thickness"])
    return [_panel(values, axis, position, thickness)
            for position in (-thickness, cad_dimensions(values)[axis])]


def _panel(values, axis, position, thickness):
    dimensions = list(cad_dimensions(values))
    origin = [0., 0., 0.]
    origin[axis], dimensions[axis] = position, thickness
    if values["boundary"] == "Cuboid":
        return cad_box(origin, dimensions)
    lateral = [index for index in range(3) if index != axis]
    radius = float(values.get("radius", 0)) or min(dimensions[index] for index in lateral) * CAD_HALF
    for index in lateral:
        origin[index] = dimensions[index] * CAD_HALF
    return cad_cylinder(origin, radius, thickness, axis)

