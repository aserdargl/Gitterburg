from __future__ import annotations

import numpy as np

from core.libraries import lattice_library
from services.accelerated_field_stabilizer import (
    accelerated_field_shell_slices,
)
from services.compute_backend_constants import (
    ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS,
)
from services.lattice_variant import (
    lattice_sheet_reference_distance,
    normalized_lattice_variant,
)
from services.lattice_variant_constants import LATTICE_VARIANT_SHEET
from services.model_grid_builder import ModelGrid
from services.phase_origin import shifted_phase_coordinates
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY
from services.unit_cell_metric import transform_lattice_phase_coordinates


def stabilize_accelerated_lattice_field(
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, object],
) -> np.ndarray:
    """Stabilize lattice seams against the canonical CPU field."""
    raw = np.asarray(field, dtype=np.float32)
    reference = _reference_distance(raw, values)
    if raw.size <= ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS:
        return _variant_field(_reference_field(grid, values), reference)
    result = _variant_field(raw, reference)
    for index in accelerated_field_shell_slices(raw.shape):
        cpu_slice = _reference_slice(grid, values, index)
        result[index] = _variant_field(cpu_slice, reference)
    return result


def _reference_distance(
    field: np.ndarray,
    values: dict[str, object],
) -> float | None:
    variant = normalized_lattice_variant(values.get("lattice_variant"))
    if variant != LATTICE_VARIANT_SHEET:
        return None
    return lattice_sheet_reference_distance(field)


def _variant_field(field: np.ndarray, reference: float | None) -> np.ndarray:
    raw = np.asarray(field, dtype=np.float32)
    if reference is None:
        return raw
    return np.abs(raw - reference).astype(np.float32, copy=False)


def _reference_field(
    grid: ModelGrid,
    values: dict[str, object],
) -> np.ndarray:
    coordinates = _reference_coordinates(grid, values)
    return lattice_library(
        str(values[TPMS_STRUCTURE_KEY]),
        *coordinates,
    )


def _reference_slice(grid, values, index) -> np.ndarray:
    coordinates = _reference_coordinates(grid, values, index)
    return lattice_library(
        str(values[TPMS_STRUCTURE_KEY]),
        *coordinates,
    )


def _reference_coordinates(grid, values, index=None):
    coordinates = (grid.x_grid, grid.y_grid, grid.z_grid)
    if index is not None:
        coordinates = tuple(coordinate[index] for coordinate in coordinates)
    shifted = shifted_phase_coordinates(values, coordinates)
    return transform_lattice_phase_coordinates(values, *shifted)
