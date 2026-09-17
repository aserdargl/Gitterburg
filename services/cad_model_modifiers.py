"""Apply supported modifiers to the authoritative CAD solid."""

from services.cad_boundary_geometry import cad_boundary
from services.cad_boundary_layers import cad_boundary_layer
from services.cad_geometry_operations import fuse_solids, subtract_solids
from services.cad_sandwich_geometry import cad_sandwich_panels
from services.cad_sandwich_rounding import round_cad_sandwich
from services.cad_modifier_constants import CAD_MODIFIER_STAGE
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.result import Result


def apply_cad_modifiers(shape, values, cancel_check):
    """Return modified native geometry or an explicit CAD-kernel failure."""
    try:
        return Result.ok(_apply(shape, values, cancel_check))
    except Exception as error:
        return Result.fail(str(error))


def _apply(shape, values, cancel_check):
    set_generation_stage(CAD_MODIFIER_STAGE)
    _raise_if_cancelled(cancel_check)
    if values.get("boundary_layers_enabled"):
        shape = fuse_solids([shape, cad_boundary_layer(values)])
    _raise_if_cancelled(cancel_check)
    panels = cad_sandwich_panels(values)
    if panels:
        shape = round_cad_sandwich(fuse_solids([shape, *panels]), values)
    if values.get("negative_geometry"):
        shape = subtract_solids(cad_boundary(values), shape)
    _raise_if_cancelled(cancel_check)
    return shape
