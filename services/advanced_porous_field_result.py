from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AdvancedPorousBinaryField:
    """Binary field payload ready for advanced porous mesh building."""

    binary: np.ndarray
    visualization_field: np.ndarray
    visualization_label: str
    description: str
    profile: dict[str, float]

