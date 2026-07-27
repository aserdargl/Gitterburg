from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from services.advanced_porous_spinodal_solver import (
    CahnHilliardSolverSettings,
)


@dataclass(frozen=True)
class CahnHilliardComputeRequest:
    """Carries one CPU/GPU Cahn-Hilliard simulation request."""

    initial_field: np.ndarray
    lengths: tuple[float, float, float]
    settings: CahnHilliardSolverSettings
    iterations: int
    snapshot_step: int
    preference: str
    progress_callback: Callable[[int, int], None] | None = None
    cancellation_probe: Callable[[], None] | None = None

