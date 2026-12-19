"""Float64 TPMS equation evaluation, gradients and surface projection in millimetres."""

import numpy as np

from core.libraries import TPMS_FUNCTIONS
from tools.tpms_equation_step_constants import GRADIENT_STEP, NEWTON_ITERATIONS, NEWTON_TOLERANCE


class TpmsField:
    """One TPMS equation with period ``cell_size`` and iso-level ``level``."""

    def __init__(self, name: str, cell_size: float, level: float = 0.0):
        self.name = name
        self.function = TPMS_FUNCTIONS[name]
        self.cell_size = float(cell_size)
        self.level = float(level)
        self.scale = 2.0 * np.pi / self.cell_size

    def value(self, points):
        """Return equation minus level at millimetre points (..., 3)."""
        phase = np.asarray(points, dtype=np.float64) * self.scale
        return np.asarray(self.function(phase[..., 0], phase[..., 1], phase[..., 2]), dtype=np.float64) - self.level

    def gradient(self, points):
        """Central-difference gradient per millimetre."""
        points = np.asarray(points, dtype=np.float64)
        step = GRADIENT_STEP * self.cell_size
        columns = []
        for axis in range(3):
            offset = np.zeros(3)
            offset[axis] = step
            columns.append((self.value(points + offset) - self.value(points - offset)) / (2.0 * step))
        return np.stack(columns, axis=-1)

    def distance_estimate(self, points):
        """First-order distance |f| / |grad f| to the iso-surface in millimetres."""
        gradient = np.linalg.norm(self.gradient(points), axis=-1)
        return np.abs(self.value(points)) / np.maximum(gradient, 1.0e-300)

    def project(self, points):
        """Move points onto the iso-surface with gradient Newton steps."""
        points = np.array(points, dtype=np.float64, copy=True)
        for _ in range(NEWTON_ITERATIONS):
            value = self.value(points)
            gradient = self.gradient(points)
            norm2 = np.maximum(np.einsum("...i,...i->...", gradient, gradient), 1.0e-300)
            points -= (value / norm2)[..., None] * gradient
            if float(np.max(np.abs(value) / np.sqrt(norm2))) <= NEWTON_TOLERANCE * self.cell_size:
                break
        return points
