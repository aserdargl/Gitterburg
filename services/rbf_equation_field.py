from __future__ import annotations

import numpy as np

RBF_DEFAULT_SIGMA = 1.0
RBF_DEFAULT_LEVEL = 0.18
RBF_CENTER_OFFSET_RATIO = 0.45
RBF_CENTER_WEIGHT = 1.0
RBF_CENTER_NEGATIVE_WEIGHT = -0.65


def evaluate_default_rbf_field(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    sigma: float = RBF_DEFAULT_SIGMA,
    level: float = RBF_DEFAULT_LEVEL,
) -> np.ndarray:
    """Evaluate the default Gaussian RBF implicit field."""
    safe_sigma = max(float(sigma), 1e-6)
    field = np.zeros_like(x_grid, dtype=np.float32)
    for weight, center in default_rbf_centers():
        dx = x_grid - center[0]
        dy = y_grid - center[1]
        dz = z_grid - center[2]
        field += float(weight) * np.exp(-(dx * dx + dy * dy + dz * dz) / (2.0 * safe_sigma * safe_sigma))
    return field - float(level)


def default_rbf_centers() -> tuple[tuple[float, tuple[float, float, float]], ...]:
    """Return the default symmetric RBF center set."""
    offset = np.pi * RBF_CENTER_OFFSET_RATIO
    return (
        (RBF_CENTER_WEIGHT, (offset, 0.0, 0.0)),
        (RBF_CENTER_WEIGHT, (-offset, 0.0, 0.0)),
        (RBF_CENTER_WEIGHT, (0.0, offset, 0.0)),
        (RBF_CENTER_WEIGHT, (0.0, -offset, 0.0)),
        (RBF_CENTER_WEIGHT, (0.0, 0.0, offset)),
        (RBF_CENTER_WEIGHT, (0.0, 0.0, -offset)),
        (RBF_CENTER_NEGATIVE_WEIGHT, (0.0, 0.0, 0.0)),
    )
