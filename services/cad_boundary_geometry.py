"""Analytic native boundaries matching the shared implicit boundary fields."""

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from services.production_model_constants import CAD_HALF
from services.cad_modifier_constants import CAD_DIMENSION_KEYS


def cad_dimensions(values):
    """Return sample dimensions in canonical XYZ order."""
    return tuple(float(values[key]) for key in CAD_DIMENSION_KEYS)


def boundary_radius(values):
    """Use the same explicit radius or inscribed default as mesh generation."""
    dimensions = cad_dimensions(values)
    relevant = dimensions if values["boundary"] == "Spherical" else dimensions[:2]
    return float(values.get("radius", 0)) or min(relevant) * CAD_HALF


def cad_boundary(values):
    """Build the requested analytic clipping volume in sample coordinates."""
    dimensions = cad_dimensions(values)
    if values.get("imported_geometry") is not None:
        from services.cad_imported_boundary import imported_cad_boundary

        return imported_cad_boundary(values["imported_geometry"], dimensions)
    if values["boundary"] == "Cuboid":
        return cad_box((0., 0., 0.), dimensions)
    center = tuple(length * CAD_HALF for length in dimensions)
    if values["boundary"] == "Spherical":
        return BRepPrimAPI_MakeSphere(gp_Pnt(*center), boundary_radius(values)).Shape()
    return cad_cylinder((center[0], center[1], 0.), boundary_radius(values), dimensions[2])


def cad_box(origin, dimensions):
    """Create an axis-aligned box from a lower corner and lengths."""
    return BRepPrimAPI_MakeBox(gp_Pnt(*origin), *dimensions).Shape()


def cad_cylinder(origin, radius, height, axis=2):
    """Create a capped cylinder along a selected positive Cartesian axis."""
    direction = tuple(float(index == axis) for index in range(3))
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*origin), gp_Dir(*direction)), radius, height).Shape()
