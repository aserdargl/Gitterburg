from __future__ import annotations

import numpy as np

from core.libraries import tpms_library
from services.compute_backend_constants import (
    ACCELERATED_FIELD_CPU_SHELL_PLANES,
    ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS,
)
from services.model_grid_builder import ModelGrid
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY


def stabilize_accelerated_field(
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, object],
) -> np.ndarray:
    """Re-evaluate partition seams with the canonical CPU TPMS equation."""
    structure = str(values[TPMS_STRUCTURE_KEY])
    if field.size <= ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS:
        return _reference_field(structure, grid)
    for index in accelerated_field_shell_slices(field.shape):
        field[index] = _reference_slice(structure, grid, index)
    return field


def _reference_field(structure: str, grid) -> np.ndarray:
    return np.asarray(
        tpms_library(structure, grid.x_grid, grid.y_grid, grid.z_grid),
        dtype=np.float32,
    )


def _reference_slice(structure: str, grid, index) -> np.ndarray:
    return np.asarray(
        tpms_library(
            structure,
            grid.x_grid[index],
            grid.y_grid[index],
            grid.z_grid[index],
        ),
        dtype=np.float32,
    )


def accelerated_field_shell_slices(
    shape: tuple[int, ...],
) -> tuple[tuple[slice, ...], ...]:
    """Return boundary-plane slices requiring canonical CPU stabilization."""
    result: list[tuple[slice, ...]] = []
    for axis, size in enumerate(shape):
        width = min(ACCELERATED_FIELD_CPU_SHELL_PLANES, size)
        for edge in (slice(0, width), slice(size - width, size)):
            index = [slice(None)] * len(shape)
            index[axis] = edge
            result.append(tuple(index))
    return tuple(result)
