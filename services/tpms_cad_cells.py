"""Repeat and clip one equation-driven TPMS CAD cell."""

from itertools import product

from OCP.BOPAlgo import BOPAlgo_GlueEnum
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.TopTools import TopTools_ListOfShape
from OCP.gp import gp_Trsf, gp_Vec

from services.cad_boundary_geometry import cad_boundary
from services.cad_geometry_operations import checked_solid, intersect_solids, subtract_solids
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.tpms_cad_constants import TPMS_CAD_STAGES
from services.tpms_morphology import TPMS_PHASE_B, normalized_tpms_solid_phase


def build_repeated_tpms(cell, counts, cell_size: float, values, cancel_check):
    """Fuse translated cells and clip the selected phase to the sample boundary."""
    copies = tuple(_translated_cell(cell, index, cell_size) for index in product(*(range(n) for n in counts)))
    _raise_if_cancelled(cancel_check)
    phase_a = _glued_fuse(copies)
    set_generation_stage(TPMS_CAD_STAGES[3])
    boundary = cad_boundary(values)
    if normalized_tpms_solid_phase(values) == TPMS_PHASE_B:
        return subtract_solids(boundary, phase_a)
    return intersect_solids(phase_a, boundary)


def _translated_cell(cell, index, cell_size):
    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*(value * cell_size for value in index)))
    return BRepBuilderAPI_Transform(cell, transform, True).Shape()


def _glued_fuse(shapes):
    if len(shapes) == 1:
        return checked_solid(shapes[0])
    arguments, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    arguments.Append(shapes[0])
    for shape in shapes[1:]:
        tools.Append(shape)
    return _build_fuse(arguments, tools)


def _build_fuse(arguments, tools):
    operation = BRepAlgoAPI_Fuse()
    operation.SetArguments(arguments)
    operation.SetTools(tools)
    operation.SetGlue(BOPAlgo_GlueEnum.BOPAlgo_GlueFull)
    operation.Build()
    if not operation.IsDone():
        raise ValueError("TPMS cell fusion failed.")
    operation.SimplifyResult()
    return checked_solid(operation.Shape())
