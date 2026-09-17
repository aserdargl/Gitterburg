"""Open CASCADE boundary for analytic strut unions and cuboid clipping."""

import numpy as np
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.production_model_constants import CAD_STAGES
from services.cad_geometry_operations import fuse_solids, intersect_solids
from services.cad_boundary_geometry import cad_box
from services.cad_junction_shape import cad_junction_shape
from services.node_sphere_constants import NODE_JUNCTION_NONE, NODE_JUNCTION_SPHERE
from services.result import Result


def build_cad_lattice(segments: np.ndarray, radius: float, dimensions: tuple, cancel_check, boundary=None, junction_shape=None, junction_size=0.0) -> Result:
    """Return a checked analytic CAD solid or a kernel error."""
    try:
        clip = boundary if boundary is not None else cad_box((0., 0., 0.), dimensions)
        return Result.ok(_construct(segments, radius, clip, cancel_check, junction_shape, junction_size))
    except Exception as error:
        return Result.fail(str(error))


def _construct(segments, radius, boundary, cancel_check, junction_shape, junction_size):
    set_generation_stage(CAD_STAGES[0])
    shapes = _strut_shapes(segments, radius, cancel_check, junction_shape, junction_size)
    set_generation_stage(CAD_STAGES[1])
    fused = fuse_solids(shapes)
    _raise_if_cancelled(cancel_check)
    set_generation_stage(CAD_STAGES[2])
    clipped = intersect_solids(fused, boundary)
    _raise_if_cancelled(cancel_check)
    return clipped


def _strut_shapes(segments, radius, cancel_check, junction_shape, junction_size):
    shapes = []
    for start, end in segments:
        _raise_if_cancelled(cancel_check)
        vector = end - start
        axis = gp_Ax2(gp_Pnt(*start), gp_Dir(*vector))
        shapes.append(BRepPrimAPI_MakeCylinder(axis, radius, float(np.linalg.norm(vector))).Shape())
    for point in np.unique(segments.reshape(-1, 3), axis=0):
        _raise_if_cancelled(cancel_check)
        shapes.extend(_node_shapes(point, radius, junction_shape, junction_size))
    return shapes


def _node_shapes(point, radius, junction_shape, junction_size):
    if junction_shape == NODE_JUNCTION_SPHERE and junction_size > 0:
        return [BRepPrimAPI_MakeSphere(gp_Pnt(*point), max(radius, junction_size * 0.5)).Shape()]
    shapes = [BRepPrimAPI_MakeSphere(gp_Pnt(*point), radius).Shape()]
    if junction_shape not in (None, NODE_JUNCTION_NONE) and junction_size > 0:
        shapes.append(cad_junction_shape(point, junction_size, junction_shape))
    return shapes

