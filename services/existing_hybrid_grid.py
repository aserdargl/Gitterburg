"""Exact grid reconstruction for an existing-model Hybrid conversion."""

from __future__ import annotations

from typing import Any

import numpy as np

from core.grid import get_boundary
from services.existing_hybrid_source import ExistingHybridSource


def build_existing_hybrid_grid(
    source: ExistingHybridSource,
    cell_size: Any,
    lengths: list[float],
    boundary_type: str,
    radius_value: float,
) -> tuple[np.ndarray, ...]:
    """Build coordinates with the exact shape of the preserved source fields."""
    cells = _cell_sizes(cell_size)
    from core.tiled_generation_context import tiled_generation_state

    tiled=tiled_generation_state()
    if tiled is not None:
        return tiled.existing_grid(source,cells,lengths,boundary_type,radius_value)
    axes = _real_axes(lengths, source.grid_shape)
    real = np.meshgrid(*axes, indexing="ij")
    phase = tuple(2.0 * np.pi * real[index] / cells[index] for index in range(3))
    boundary = get_boundary(*real, np.asarray(lengths), boundary_type, radius_value)
    counts = np.asarray(source.grid_shape, dtype=int)
    return (*phase, *real, boundary <= 0, boundary, counts)


def _cell_sizes(value: Any) -> np.ndarray:
    cells = np.asarray(value, dtype=float).reshape(-1)
    if cells.size == 1:
        cells = np.repeat(cells, 3)
    return np.maximum(cells[:3], 1e-9)


def _real_axes(
    lengths: list[float], shape: tuple[int, int, int]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return tuple(
        np.linspace(0.0, float(length), count, dtype=np.float32)
        for length, count in zip(lengths, shape)
    )

