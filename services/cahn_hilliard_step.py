"""Numerical steps shared by dense and disk-backed spinodal solvers."""

from __future__ import annotations

import numpy as np

from core.rust_backend import RustGridBackend, WaveNumberGrid


_RUST_SPINODAL = RustGridBackend()


def chemical_bulk_and_curvature(field: np.ndarray) -> tuple[np.ndarray, float]:
    native = _RUST_SPINODAL.cahn_hilliard_chemical_bulk(field)
    if native is not None:
        return native
    curvature = 0.5 * float(np.max(np.abs(3.0 * field ** 2 - 1.0)))
    return field ** 3 - field, curvature


def step_spectrum(
    field: np.ndarray,
    bulk: np.ndarray,
    waves: WaveNumberGrid,
    time_mobility: float,
    epsilon_squared: float,
    stabilization: float,
) -> np.ndarray:
    native = _RUST_SPINODAL.cahn_hilliard_step_spectrum(
        field, bulk, waves, time_mobility, epsilon_squared, stabilization,
    )
    if native is not None:
        return native
    if isinstance(waves, tuple):
        kx, ky, kz = np.meshgrid(*waves, indexing="ij", sparse=True)
        squared = kx + ky + kz
    else:
        squared = waves
    scale = time_mobility * squared
    numerator = field - scale * (bulk - stabilization * field)
    denominator = 1.0 + scale * (stabilization + epsilon_squared * squared)
    return numerator / denominator
