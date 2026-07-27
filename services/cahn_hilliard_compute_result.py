from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CahnHilliardComputeResult:
    """Contains a Cahn-Hilliard simulation and its actual backend."""

    field: np.ndarray
    snapshot: np.ndarray | None
    backend: str

