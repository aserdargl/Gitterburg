"""Outward native sandwich panels using the shared axis convention."""

from services.cad_boundary_geometry import cad_box, cad_cylinder, cad_dimensions
from services.production_model_constants import CAD_HALF
from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index
from services.sandwich_dimensions import panel_dimensions


def cad_sandwich_panels(values):
    """Build two panels outside the unshifted core; preserve the selected footprint."""
    if not values.get("sandwich_enabled"):
        return []
    axis = sandwich_axis_index(normalized_sandwich_axis(values))
    thickness = float(values["sandwich_thickness"])
    return [_panel(values, axis, position, thickness)
            for position in (-thickness, cad_dimensions(values)[axis])]


def _panel(values, axis, position, thickness):
    sample = cad_dimensions(values)
    dimensions = list(panel_dimensions(sample, values, normalized_sandwich_axis(values), values["boundary"], values.get("radius", 0)))
    origin = [0., 0., 0.]
    for index in range(3):
        if index != axis:
            origin[index] = (sample[index] - dimensions[index]) * CAD_HALF
    origin[axis], dimensions[axis] = position, thickness
    if values["boundary"] == "Cuboid":
        return cad_box(origin, dimensions)
    lateral = [index for index in range(3) if index != axis]
    radius = min(dimensions[index] for index in lateral) * CAD_HALF
    for index in lateral:
        origin[index] = sample[index] * CAD_HALF
    shape = cad_cylinder(origin, radius, thickness, axis)
    if dimensions[lateral[0]] == dimensions[lateral[1]]:
        return shape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform
    from OCP.gp import gp_GTrsf
    transform = gp_GTrsf()
    for index in lateral:
        scale = dimensions[index] * CAD_HALF / radius
        transform.SetValue(index + 1, index + 1, scale)
        transform.SetValue(index + 1, 4, origin[index] * (1.0 - scale))
    return BRepBuilderAPI_GTransform(shape, transform, True).Shape()
