from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PorousFieldRequest:
    """Carries inputs for one standard porous scalar-field evaluation."""

    mode: str
    values: dict[str, Any]
    shape: tuple[int, int, int]
    real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
    lengths: tuple[float, float, float] | None = None

