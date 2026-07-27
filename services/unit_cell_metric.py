"""Periodic coordinate transforms for lattice unit-cell metrics."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np


UNIT_CELL_SYSTEM_KEY = "unit_cell_system"
UNIT_CELL_CUBIC = "Cubic"
UNIT_CELL_TETRAGONAL = "Tetragonal"
UNIT_CELL_ORTHORHOMBIC = "Orthorhombic"
UNIT_CELL_SYSTEMS = (UNIT_CELL_CUBIC, UNIT_CELL_TETRAGONAL, UNIT_CELL_ORTHORHOMBIC)
UNIT_CELL_B_OVER_A_KEY = "unit_cell_b_over_a"
UNIT_CELL_C_OVER_A_KEY = "unit_cell_c_over_a"
UNIT_CELL_RATIO_MINIMUM = 0.01


def transform_lattice_phase_coordinates(values: Mapping[str, object], x_grid: np.ndarray, y_grid: np.ndarray, z_grid: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map phase coordinates to the selected lattice unit-cell metric."""
    x_scale, y_scale, z_scale = unit_cell_phase_scales(values)
    return x_grid * x_scale, y_grid * y_scale, z_grid * z_scale


def unit_cell_phase_scales(values: Mapping[str, object]) -> tuple[float, float, float]:
    """Return reciprocal phase scales for the selected unit-cell metric."""
    system = str(values.get(UNIT_CELL_SYSTEM_KEY, UNIT_CELL_CUBIC))
    if system == UNIT_CELL_TETRAGONAL:
        return 1.0, 1.0, _reciprocal_ratio(values, UNIT_CELL_C_OVER_A_KEY)
    if system == UNIT_CELL_ORTHORHOMBIC:
        return 1.0, _reciprocal_ratio(values, UNIT_CELL_B_OVER_A_KEY), _reciprocal_ratio(values, UNIT_CELL_C_OVER_A_KEY)
    return 1.0, 1.0, 1.0


def _reciprocal_ratio(values: Mapping[str, object], key: str) -> float:
    ratio = float(values.get(key, 1.0))
    return 1.0 / max(ratio, UNIT_CELL_RATIO_MINIMUM)
