from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SurfaceComputeResult:
    """Contain final host mesh arrays and scalar volume counters."""

    vertices: np.ndarray
    faces: np.ndarray
    field_sample: np.ndarray
    solid_count: int
    total_valid: int
    tpms_support_section: np.ndarray | None = None
