from __future__ import annotations

from typing import Any

import numpy as np

from services.model_grid_builder import ModelGrid

SealFlags = tuple[bool, bool, bool, bool, bool, bool]


def padded_signed_field(cupy: Any, signed: Any, flags: SealFlags) -> Any:
    """Pad only model boundaries that must be closed by the isosurface."""
    padding = seal_padding(flags)
    if not any(low or high for low, high in padding):
        return signed
    return cupy.pad(signed, padding, mode="constant", constant_values=1.0)


def seal_padding(flags: SealFlags) -> tuple[tuple[int, int], ...]:
    """Convert ordered low/high boundary flags to array padding."""
    return tuple(
        (int(flags[index]), int(flags[index + 1]))
        for index in range(0, len(flags), 2)
    )


def grid_spacing(grid: ModelGrid) -> tuple[float, float, float]:
    """Return physical spacing along each grid axis."""
    axes = _real_axes(grid)
    return tuple(
        float(axis[1] - axis[0]) if len(axis) > 1 else 1.0
        for axis in axes
    )


def padded_origin(
    grid: ModelGrid,
    flags: SealFlags,
    spacing: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Return physical origin after low-side sealing padding."""
    starts = tuple(float(axis[0]) for axis in _real_axes(grid))
    padding = seal_padding(flags)
    return tuple(
        start - low * step
        for start, (low, _), step in zip(starts, padding, spacing)
    )


def _real_axes(grid: ModelGrid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        grid.real_x[:, 0, 0],
        grid.real_y[0, :, 0],
        grid.real_z[0, 0, :],
    )

