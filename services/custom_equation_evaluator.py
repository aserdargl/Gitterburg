from __future__ import annotations

import numpy as np

from core.libraries import evaluate_custom_equation, parse_custom_parameters
from services.custom_equation_catalog import get_custom_equation


def evaluate_saved_custom_equation(
    family: str,
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray | None:
    """Evaluate a saved custom equation when the selected name is user-defined."""
    item = get_custom_equation(family, name)
    if item is None:
        return None
    parameters = parse_custom_parameters(item.parameters)
    return evaluate_custom_equation(item.equation, x_grid, y_grid, z_grid, parameters)

