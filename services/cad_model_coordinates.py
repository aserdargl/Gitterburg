"""Preserve the shared padded-grid coordinate convention for native CAD."""

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Trsf, gp_Vec

from services.model_generation_context import build_model_generation_context
from services.model_service_shape_fields import _boundary_layer_padding
from services.production_model_constants import CAD_HALF
from services.z_origin import normalized_z_origin
from services.z_origin_constants import Z_ORIGIN_CENTERED, Z_ORIGIN_MODE_KEY


def position_cad_model(shape, values):
    """Translate the B-rep and return its generation grid bounds before tessellation."""
    context = build_model_generation_context(values, _boundary_layer_padding)
    centered = normalized_z_origin(values.get(Z_ORIGIN_MODE_KEY)) == Z_ORIGIN_CENTERED
    z_shift = -context.grid_lengths[2] * CAD_HALF if centered else 0.
    offset = list(context.object_offset)
    offset[2] += z_shift
    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*offset))
    positioned = BRepBuilderAPI_Transform(shape, transform, True).Shape()
    minimum = (0., 0., z_shift)
    maximum = tuple(length + low for length, low in zip(context.grid_lengths, minimum))
    return positioned, minimum, maximum, context.grid_lengths

