"""Orchestrate the first equation-driven TPMS native CAD implementation."""

from math import prod

from services.cad_surface_settings import cad_surface_tolerance
from services.model_service_fields import GenerationCancelledError, _raise_if_cancelled, set_generation_stage
from services.result import Result
from services.tpms_cad_atlas import tpms_patch_descriptors
from services.tpms_cad_cells import build_repeated_tpms
from services.tpms_cad_constants import (
    TPMS_CAD_BUILD_NOTICE, TPMS_CAD_EXPECTED_PATCHES, TPMS_CAD_FACE_TOLERANCE_SCALE,
    TPMS_CAD_GRID_SIZE, TPMS_CAD_MINIMUM_KERNEL_TOLERANCE_MM, TPMS_CAD_SEWING_TOLERANCE_SCALE,
    TPMS_CAD_STAGES, TPMS_CAD_TOLERANCE_NOTICE, TPMS_CAD_VALIDATION_SIZE,
)
from services.tpms_cad_surface import fit_tpms_surfaces, sampled_surface_deviation
from services.tpms_cad_topology import build_tpms_cell


def generate_tpms_cad(values, counts, cancel_check=None) -> Result:
    """Build TPMS CAD from its equation and return shape plus measured metadata."""
    try:
        return _generate(values, counts, cancel_check)
    except GenerationCancelledError:
        raise
    except Exception as error:
        return Result.fail(TPMS_CAD_BUILD_NOTICE.format(error=error))


def _generate(values, counts, cancel_check):
    cell_size = float(values["cell"])
    descriptors = tpms_patch_descriptors()
    if len(descriptors) != TPMS_CAD_EXPECTED_PATCHES:
        raise ValueError("TPMS analytic atlas is incomplete.")
    set_generation_stage(TPMS_CAD_STAGES[0])
    surfaces = fit_tpms_surfaces(descriptors, cell_size, TPMS_CAD_GRID_SIZE)
    deviation = sampled_surface_deviation(surfaces, descriptors, cell_size, TPMS_CAD_VALIDATION_SIZE)
    _raise_if_cancelled(cancel_check)
    return _assemble(values, counts, surfaces, deviation, cancel_check)


def _assemble(values, counts, surfaces, deviation, cancel_check):
    target = cad_surface_tolerance(values).value
    if deviation > target:
        return Result.fail(f"{TPMS_CAD_TOLERANCE_NOTICE} Measured {deviation:.9g} mm; target {target:.9g} mm.")
    cell_size = float(values["cell"])
    set_generation_stage(TPMS_CAD_STAGES[1])
    cell = build_tpms_cell(surfaces, cell_size, *_kernel_tolerances(cell_size))
    set_generation_stage(TPMS_CAD_STAGES[2])
    shape = build_repeated_tpms(cell, counts, cell_size, values, cancel_check)
    metadata = {"cad_tpms_sampled_deviation_mm": deviation, "cad_tpms_target_mm": target,
                "cad_tpms_cell_count": prod(counts), "cad_tpms_patch_count_per_cell": len(surfaces)}
    return Result.ok((shape, metadata))


def _kernel_tolerances(cell_size):
    minimum = TPMS_CAD_MINIMUM_KERNEL_TOLERANCE_MM
    face = max(minimum, cell_size * TPMS_CAD_FACE_TOLERANCE_SCALE)
    sewing = max(minimum, cell_size * TPMS_CAD_SEWING_TOLERANCE_SCALE)
    return face, sewing
