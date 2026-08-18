from __future__ import annotations

from typing import Any

import numpy as np
from scipy.ndimage import uniform_filter

from services.fusion_density_constants import (
    DEFAULT_LOCAL_DENSITY_CELL_MM,
    LOCAL_DENSITY_FILTER_MODE,
    LOCAL_DENSITY_MIN_WINDOW_VOXELS,
    PERCENT_SCALE,
    STRUCTURE_CELL_KEY,
)
from services.model_service_constants import FUSION_RESULT_MODES


def build_fusion_density_field(
    mode: str,
    values: dict[str, Any],
    signed_field: np.ndarray | None,
    lengths: tuple[float, float, float],
) -> np.ndarray | None:
    """Return local solid-volume percentages from the final Fusion field."""
    if mode not in FUSION_RESULT_MODES or signed_field is None:
        return None
    signed = _valid_signed_field(signed_field)
    if signed is None:
        return None
    return _filtered_local_density(signed, _density_window(values, signed.shape, lengths))


def _valid_signed_field(signed_field: np.ndarray) -> np.ndarray | None:
    signed = np.asarray(signed_field)
    return signed if signed.ndim == 3 and signed.size else None


def _filtered_local_density(
    signed: np.ndarray,
    window: tuple[int, int, int],
) -> np.ndarray:
    density = uniform_filter(
        signed <= 0.0, size=window, output=np.float32,
        mode=LOCAL_DENSITY_FILTER_MODE,
    )
    density *= np.float32(PERCENT_SCALE)
    return density


def _density_window(
    values: dict[str, Any],
    shape: tuple[int, int, int],
    lengths: tuple[float, float, float],
) -> tuple[int, int, int]:
    cell = _representative_cell(values)
    return tuple(
        _axis_window(cell, float(length), int(samples))
        for length, samples in zip(lengths, shape)
    )


def _representative_cell(values: dict[str, Any]) -> float:
    structures = list(values.get("structures", []))
    cells = [
        max(float(item.get(STRUCTURE_CELL_KEY, DEFAULT_LOCAL_DENSITY_CELL_MM)), 1e-9)
        for item in structures
    ]
    return max(cells, default=DEFAULT_LOCAL_DENSITY_CELL_MM)


def _axis_window(cell: float, length: float, samples: int) -> int:
    spacing = max(length / max(samples - 1, 1), 1e-9)
    desired = max(int(round(cell / spacing)), LOCAL_DENSITY_MIN_WINDOW_VOXELS)
    bounded = min(desired, max(samples, 1))
    if bounded % 2 == 0:
        bounded = bounded - 1 if bounded == samples else bounded + 1
    return max(bounded, 1)
