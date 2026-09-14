"""The mesh connectivity and certified per-patch displacement envelope."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class StepQuadPlan:
    """Keep every source triangle exactly once, paired or individually retained."""

    quads: np.ndarray
    triangles: np.ndarray
    bounds_mm: np.ndarray

    @property
    def maximum_distance_mm(self) -> float:
        """Return the largest selected quad's conservative mesh-distance envelope."""
        return float(self.bounds_mm.max(initial=0))

