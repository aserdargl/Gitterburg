"""Recover and position a verified native imported clipping solid."""

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Trsf

from services.cad_geometry_operations import checked_solid
from services.geometry_box_fit import geometry_box_transform
from services.step_native_kernel import native_step_shape


def imported_cad_boundary(imported, dimensions):
    """Fit the authoritative snapshot with the same transform as its display surface."""
    source = imported.step_native_source
    shape = checked_solid(native_step_shape(source.kind, source.payload))
    scale, offset = geometry_box_transform(imported.mesh.bounds, dimensions)
    transform = gp_Trsf()
    transform.SetValues(scale, 0., 0., offset[0], 0., scale, 0., offset[1], 0., 0., scale, offset[2])
    return checked_solid(BRepBuilderAPI_Transform(shape, transform, True).Shape())

