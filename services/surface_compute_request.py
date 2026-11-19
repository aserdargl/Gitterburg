from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from services.model_grid_builder import ModelGrid


@dataclass(frozen=True)
class SurfaceComputeRequest:
    """Describe one GPU-resident TPMS surface extraction request."""

    grid: ModelGrid
    values: dict[str, Any]
    threshold: float | np.ndarray
    gap_threshold: float | None
    seal_flags: tuple[bool, bool, bool, bool, bool, bool]
    owned_slices: tuple[slice, slice, slice]
    sample_indices: tuple[np.ndarray, np.ndarray, np.ndarray]
    capture_base_section: bool = False
