from __future__ import annotations

import numpy as np

from core.auxetic_reentrant import reentrant_honeycomb_field
from services.accelerated_field_stabilizer import (
    accelerated_field_shell_slices,
)
from services.compute_backend_constants import (
    ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS,
)
from services.model_grid_builder import ModelGrid


def stabilize_accelerated_auxetic_field(
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, object],
) -> np.ndarray:
    """Stabilize auxetic partition seams against the CPU equation."""
    result = np.asarray(field, dtype=np.float32)
    angle = float(values.get("auxetic_angle", 60.0))
    if result.size <= ACCELERATED_FIELD_FULL_STABILIZATION_MAX_VOXELS:
        return _reference_field(grid, angle)
    for index in accelerated_field_shell_slices(result.shape):
        result[index] = _reference_slice(grid, angle, index)
    return result


def _reference_field(grid: ModelGrid, angle: float) -> np.ndarray:
    return reentrant_honeycomb_field(
        grid.x_grid, grid.y_grid, grid.z_grid, angle,
    )


def _reference_slice(grid, angle: float, index) -> np.ndarray:
    return reentrant_honeycomb_field(
        grid.x_grid[index], grid.y_grid[index], grid.z_grid[index], angle,
    )

