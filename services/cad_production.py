"""Native CAD generation entry point, independent of mesh extraction."""

from math import isfinite
from time import perf_counter

from services.node_sphere_constants import (
    NODE_JUNCTION_DEFAULT_SHAPE, NODE_JUNCTION_SHAPE_KEY, NODE_SPHERE_DIAMETER_KEY,
)
from services.node_sphere_validation import validate_node_spheres
from services.cad_lattice_geometry import cad_lattice_radius, cad_lattice_segments
from services.cad_production_policy import validate_cad_production
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.production_model_constants import CAD_HALF, CAD_RADIUS_NOTICE, CAD_STAGES, CAD_VALIDATION_STAGE
from services.result import Result


def generate_cad_model(mode: str, values: dict, cancel_check=None) -> Result:
    """Validate native support before loading the CAD kernel or constructing geometry."""
    set_generation_stage(CAD_VALIDATION_STAGE)
    spheres = validate_node_spheres(mode, values)
    if not spheres.is_success:
        return spheres
    supported = validate_cad_production(mode, values)
    if not supported.is_success:
        return supported
    _raise_if_cancelled(cancel_check)
    if values.get("lattice_family") == "tpms":
        return _generate_tpms(values, supported.value, cancel_check)
    radius = _validated_lattice_radius(values)
    return _generate(values, supported.value, radius.value, cancel_check) if radius.is_success else radius


def _validated_lattice_radius(values) -> Result:
    radius = cad_lattice_radius(values)
    if not isfinite(radius) or not 0 < radius < float(values["cell"]) * CAD_HALF:
        return Result.fail(CAD_RADIUS_NOTICE)
    return Result.ok(radius)


def _generate(values, counts, radius, cancel_check):
    from services.cad_production_model import assemble_cad_model
    from services.cad_model_modifiers import apply_cad_modifiers

    started = perf_counter()
    result = _build_lattice(values, counts, radius, cancel_check)
    if result.is_success:
        result = apply_cad_modifiers(result.value, values, cancel_check)
    if not result.is_success:
        return result
    _raise_if_cancelled(cancel_check)
    set_generation_stage(CAD_STAGES[3])
    return Result.ok(assemble_cad_model(result.value, values, radius, started))


def _build_lattice(values, counts, radius, cancel_check):
    from services.cad_lattice_kernel import build_cad_lattice
    from services.cad_boundary_geometry import cad_boundary, cad_dimensions

    segments = cad_lattice_segments(values, counts)
    junction_size = float(values.get(NODE_SPHERE_DIAMETER_KEY, 0.0))
    junction_shape = values.get(NODE_JUNCTION_SHAPE_KEY, NODE_JUNCTION_DEFAULT_SHAPE)
    return build_cad_lattice(
        segments, radius, cad_dimensions(values), cancel_check,
        cad_boundary(values), junction_shape, junction_size,
    )


def _generate_tpms(values, counts, cancel_check):
    from services.cad_production_model import assemble_cad_model
    from services.tpms_cad_generation import generate_tpms_cad

    started = perf_counter()
    result = generate_tpms_cad(values, counts, cancel_check)
    if not result.is_success:
        return result
    shape, metadata = result.value
    _raise_if_cancelled(cancel_check)
    set_generation_stage(CAD_STAGES[3])
    return Result.ok(assemble_cad_model(shape, values, 0.0, started, metadata))
