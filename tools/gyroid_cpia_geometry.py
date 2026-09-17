"""Generate a smooth two-patch graph from the Gyroid implicit equation."""

import numpy as np

from tools.gyroid_cpia_constants import CELL_SIZE_MM, PHASE_HALF_WIDTH


def gyroid_value(points):
    """Evaluate the normalized Gyroid nodal equation at phase coordinates."""
    x, y, z = np.moveaxis(np.asarray(points, dtype=np.float64), -1, 0)
    return np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)


def gyroid_height(x_phase, y_phase):
    """Solve the local zero-level Gyroid branch analytically for z."""
    coefficient_cos = np.sin(y_phase)
    coefficient_sin = np.cos(x_phase)
    radius = np.hypot(coefficient_cos, coefficient_sin)
    phase = np.arctan2(coefficient_cos, coefficient_sin)
    target = -np.sin(x_phase) * np.cos(y_phase) / radius
    return np.arcsin(np.clip(target, -1.0, 1.0)) - phase


def patch_grid(x_start, x_end, size):
    """Sample one regular parameter patch in millimetres using float64."""
    x_values = np.linspace(x_start, x_end, size, dtype=np.float64)
    y_values = np.linspace(-PHASE_HALF_WIDTH, PHASE_HALF_WIDTH, size, dtype=np.float64)
    x_phase, y_phase = np.meshgrid(x_values, y_values, indexing="ij")
    z_phase = gyroid_height(x_phase, y_phase)
    return np.stack((x_phase, y_phase, z_phase), axis=-1) * CELL_SIZE_MM / (2.0 * np.pi)


def adjoining_patch_grids(size):
    """Return left and right analytic patches sharing the x=0 seam."""
    left = patch_grid(-PHASE_HALF_WIDTH, 0.0, size)
    right = patch_grid(0.0, PHASE_HALF_WIDTH, size)
    return left, right

