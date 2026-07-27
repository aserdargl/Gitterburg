"""Area calculation for an axis-aligned rasterized field section."""

import numpy as np


def rasterized_section_area(
    slice_values: np.ndarray,
    grid_min: np.ndarray,
    grid_max: np.ndarray,
    axis_index: int,
) -> float:
    """Return the area represented by non-positive raster cells."""
    values = np.asarray(slice_values, dtype=np.float32)
    if values.ndim != 2 or min(values.shape) < 2:
        return 0.0
    cell_values = _cell_center_values(values)
    cell_count = int(np.count_nonzero(cell_values <= 0.0))
    return float(cell_count) * _cell_area(values.shape, grid_min, grid_max, axis_index)


def _cell_center_values(values: np.ndarray) -> np.ndarray:
    return 0.25 * (
        values[:-1, :-1]
        + values[1:, :-1]
        + values[:-1, 1:]
        + values[1:, 1:]
    )


def _cell_area(shape, grid_min, grid_max, axis_index: int) -> float:
    remaining_axes = [index for index in range(3) if index != axis_index]
    first, second = remaining_axes
    first_spacing = _axis_spacing(shape[0], grid_min, grid_max, first)
    second_spacing = _axis_spacing(shape[1], grid_min, grid_max, second)
    return first_spacing * second_spacing


def _axis_spacing(count: int, grid_min, grid_max, axis_index: int) -> float:
    span = float(grid_max[axis_index]) - float(grid_min[axis_index])
    return max(span, 0.0) / max(int(count) - 1, 1)

