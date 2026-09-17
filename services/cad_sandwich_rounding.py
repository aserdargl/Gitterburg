"""Fillet panel contact edges while preserving existing native material."""

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from services.cad_boundary_geometry import cad_dimensions
from services.cad_geometry_operations import checked_solid, solid_volume
from services.cad_modifier_constants import CAD_GEOMETRY_TOLERANCE, CAD_ROUNDING_NOTICE, CAD_VOLUME_TOLERANCE
from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY


def round_cad_sandwich(shape, values):
    """Apply the requested contact fillets; fail rather than silently omit rounding."""
    radius = float(values.get(SANDWICH_ROUNDING_KEY, 0.))
    if radius <= 0:
        return shape
    axis = sandwich_axis_index(normalized_sandwich_axis(values))
    dimensions = cad_dimensions(values)
    operation = BRepFilletAPI_MakeFillet(shape)
    for edge in _contact_edges(shape, axis, dimensions):
        operation.Add(radius, edge)
    operation.Build()
    if not operation.IsDone():
        raise ValueError(CAD_ROUNDING_NOTICE)
    return _preserved_material(shape, checked_solid(operation.Shape()))


def _contact_edges(shape, axis, dimensions):
    explorer = TopExp_Explorer(shape, TopAbs_EDGE)
    seen = []
    while explorer.More():
        edge = TopoDS.Edge_s(explorer.Current())
        bounds = Bnd_Box()
        BRepBndLib.AddOptimal_s(edge, bounds, False, False)
        if _is_contact(bounds.Get(), axis, dimensions) and not any(edge.IsSame(item) for item in seen):
            seen.append(edge)
            yield edge
        explorer.Next()


def _is_contact(bounds, axis, dimensions):
    tolerance = CAD_GEOMETRY_TOLERANCE
    on_panel = any(abs(bounds[axis] - level) < tolerance and abs(bounds[axis + 3] - level) < tolerance
                   for level in (0., dimensions[axis]))
    if not on_panel:
        return False
    for index in range(3):
        if index == axis:
            continue
        if any(abs(bounds[index] - level) < tolerance and abs(bounds[index + 3] - level) < tolerance
               for level in (0., dimensions[index])):
            return False
    return True


def _preserved_material(original, rounded):
    removed = BRepAlgoAPI_Cut(original, rounded)
    removed.Build()
    tolerance = CAD_VOLUME_TOLERANCE * max(1., solid_volume(original))
    if not removed.IsDone() or solid_volume(removed.Shape()) > tolerance:
        raise ValueError(CAD_ROUNDING_NOTICE)
    if solid_volume(rounded) <= solid_volume(original):
        raise ValueError(CAD_ROUNDING_NOTICE)
    return rounded

