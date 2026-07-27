from __future__ import annotations

from typing import Any

import numpy as np

from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    CUDA_COMPUTE_BACKEND,
)
from services.porous_field_request import PorousFieldRequest
from services.result import Result


POROUS_FIELD_MODES = frozenset({"Voronoi Cell", "Stochastic Foam"})


class CudaPorousFieldBackend:
    """Evaluate standard porous fields through CuPy."""

    identifier = COMPUTE_BACKEND_CUDA
    label = CUDA_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cupy: Any | None = None

    def supports(self, mode: str) -> bool:
        """Return whether CUDA implements the porous mode."""
        return mode in POROUS_FIELD_MODES

    def warmup(self) -> Result[str]:
        """Initialize CUDA and validate array execution."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            runtime.value.zeros(1).get()
            return Result.ok("CUDA porous backend ready")
        except Exception as error:
            return Result.fail(f"CUDA porous warmup failed: {error}")

    def evaluate(self, request: PorousFieldRequest) -> Result[np.ndarray]:
        """Evaluate a standard porous field on CUDA."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            if request.mode == "Voronoi Cell":
                return Result.ok(_voronoi_field(runtime.value, request))
            return Result.ok(_foam_field(runtime.value, request))
        except Exception as error:
            return Result.fail(f"CUDA porous evaluation failed: {error}")

    def _runtime(self) -> Result[Any]:
        if self._cupy is not None:
            return Result.ok(self._cupy)
        try:
            import cupy
            if cupy.cuda.runtime.getDeviceCount() < 1:
                return Result.fail("No CUDA device is available.")
            self._cupy = cupy
            return Result.ok(cupy)
        except Exception as error:
            return Result.fail(f"CuPy CUDA initialization failed: {error}")


def _voronoi_field(cupy, request: PorousFieldRequest) -> np.ndarray:
    coordinates = request.real_coordinates
    if coordinates is None or request.lengths is None:
        raise ValueError("Voronoi coordinates and lengths are required.")
    seeds = _seeds(request.values, request.lengths)
    device_coordinates = tuple(cupy.asarray(axis) for axis in coordinates)
    nearest = cupy.full(request.shape, cupy.inf, dtype=cupy.float32)
    second = cupy.full(request.shape, cupy.inf, dtype=cupy.float32)
    for seed in seeds:
        distance = _distance(cupy, device_coordinates, seed)
        better = distance < nearest
        second = cupy.where(better, nearest, cupy.minimum(second, distance))
        nearest = cupy.where(better, distance, nearest)
    return cupy.asnumpy(second - nearest)


def _seeds(values, lengths) -> np.ndarray:
    rng = np.random.default_rng(int(values.get("random_seed", 42)))
    count = int(values.get("seed_count", 24))
    return rng.random((count, 3), dtype=np.float32) * np.asarray(
        lengths, dtype=np.float32,
    )


def _distance(cupy, coordinates, seed):
    squared = sum(
        (coordinates[index] - seed[index]) ** 2 for index in range(3)
    )
    return cupy.sqrt(squared).astype(cupy.float32, copy=False)


def _foam_field(cupy, request: PorousFieldRequest) -> np.ndarray:
    from cupyx.scipy.ndimage import gaussian_filter

    rng = np.random.default_rng(int(request.values.get("random_seed", 42)))
    noise = rng.standard_normal(request.shape, dtype=np.float32)
    sigma = max(float(request.values.get("foam_sigma", 1.6)), 0.25)
    field = gaussian_filter(cupy.asarray(noise), sigma=sigma, mode="reflect")
    field -= cupy.mean(field)
    deviation = cupy.std(field)
    if float(deviation) > 1e-8:
        field /= deviation
    return cupy.asnumpy(field).astype(np.float32, copy=False)

