from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.fft import fftfreq, fftn, ifftn


@dataclass(frozen=True)
class CahnHilliardSolverSettings:
    """Numerical settings for the periodic Cahn-Hilliard solver."""

    mobility: float
    epsilon: float
    time_step: float
    stabilization: float


def simulate_cahn_hilliard(
    initial_field: np.ndarray,
    lengths: tuple[float, float, float],
    settings: CahnHilliardSolverSettings,
    iterations: int,
    snapshot_step: int,
    progress_callback: Callable[[int, int], None] | None = None,
    cancellation_probe: Callable[[], None] | None = None,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Evolve a periodic field while preserving its spatial mean."""
    field = np.asarray(initial_field, dtype=np.float64).copy()
    wave_number_squared = _wave_number_squared(field.shape, lengths)
    snapshot = None
    for step in range(1, iterations + 1):
        if cancellation_probe is not None:
            cancellation_probe()
        field = advance_cahn_hilliard(field, wave_number_squared, settings)
        if progress_callback is not None:
            progress_callback(step, iterations)
        if step == snapshot_step:
            snapshot = field.copy()
    return field, snapshot


def advance_cahn_hilliard(
    field: np.ndarray,
    wave_number_squared: np.ndarray,
    settings: CahnHilliardSolverSettings,
) -> np.ndarray:
    """Advance one stabilized semi-implicit Fourier-spectral time step."""
    field_spectrum = fftn(field)
    chemical_bulk = fftn(field ** 3 - field)
    scale = settings.time_step * settings.mobility * wave_number_squared
    stabilization = _stabilization(field, settings.stabilization)
    numerator = field_spectrum - scale * (chemical_bulk - stabilization * field_spectrum)
    denominator = 1.0 + scale * (stabilization + settings.epsilon ** 2 * wave_number_squared)
    return ifftn(numerator / denominator).real


def cahn_hilliard_free_energy(
    field: np.ndarray,
    lengths: tuple[float, float, float],
    epsilon: float,
) -> float:
    """Return the periodic discrete Ginzburg-Landau free energy."""
    values = np.asarray(field, dtype=np.float64)
    wave_number_squared = _wave_number_squared(values.shape, lengths)
    spectrum = fftn(values)
    gradient_sum = np.sum(wave_number_squared * np.abs(spectrum) ** 2) / values.size
    bulk_sum = np.sum(0.25 * (values ** 2 - 1.0) ** 2)
    cell_volume = np.prod(lengths) / values.size
    return float(cell_volume * (bulk_sum + 0.5 * epsilon ** 2 * gradient_sum))


def periodic_lengths_for_endpoint_grid(
    shape: tuple[int, ...],
    extents: tuple[float, ...],
) -> tuple[float, ...]:
    """Return periodic lengths consistent with endpoint-inclusive mesh samples."""
    return tuple(extent * size / max(size - 1, 1) for size, extent in zip(shape, extents))


def _stabilization(field: np.ndarray, minimum: float) -> float:
    curvature_bound = 0.5 * float(np.max(np.abs(3.0 * field ** 2 - 1.0)))
    return max(minimum, curvature_bound)


def _wave_number_squared(
    shape: tuple[int, ...],
    lengths: tuple[float, ...],
) -> np.ndarray:
    result = np.zeros(shape, dtype=np.float64)
    for axis, (size, length) in enumerate(zip(shape, lengths)):
        reshape = [1] * len(shape)
        reshape[axis] = size
        wave_numbers = 2.0 * np.pi * fftfreq(size, d=length / size)
        result += wave_numbers.reshape(reshape) ** 2
    return result
