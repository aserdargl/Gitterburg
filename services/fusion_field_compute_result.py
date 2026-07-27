from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FusionFieldComputeResult:
    """Accelerated Fusion component field and its actual backend label."""

    field: np.ndarray
    backend: str

