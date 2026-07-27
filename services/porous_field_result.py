from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PorousFieldResult:
    """Contains a porous field and its actual compute backend label."""

    field: np.ndarray
    backend: str

