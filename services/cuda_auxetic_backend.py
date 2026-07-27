from __future__ import annotations

from functools import reduce
from typing import Any

import numpy as np

from services.accelerated_auxetic_stabilizer import (
    stabilize_accelerated_auxetic_field,
)
from services.auxetic_compute_support import supports_accelerated_auxetic
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    CUDA_COMPUTE_BACKEND,
)
from services.model_grid_builder import ModelGrid
from services.result import Result
from services.tpms_signed_field import signed_tpms_field


class CudaAuxeticBackend:
    """Evaluate the re-entrant honeycomb distance field on CUDA."""

    identifier = COMPUTE_BACKEND_CUDA
    label = CUDA_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cupy: Any | None = None

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact CUDA auxetic implementation."""
        return supports_accelerated_auxetic(mode, values, family)

    def warmup(self) -> Result[str]:
        """Initialize CUDA and execute a minimal auxetic operation."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            runtime.value.hypot(runtime.value.ones(1), 1.0).get()
            return Result.ok("CUDA auxetic backend ready")
        except Exception as error:
            return Result.fail(f"CUDA auxetic warmup failed: {error}")

    def evaluate_field(self, grid: ModelGrid, values: dict[str, Any]) -> Result[np.ndarray]:
        """Return a CUDA-evaluated re-entrant honeycomb field."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            return Result.ok(_host_field(runtime.value, grid, values))
        except Exception as error:
            return Result.fail(f"CUDA auxetic evaluation failed: {error}")

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Return a CUDA auxetic field and canonical signed field."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "CUDA auxetic evaluation failed.")
        signed = signed_tpms_field(
            result.value, grid, values, threshold, gap_threshold,
        )
        return Result.ok((result.value, signed))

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


def _evaluate_auxetic(cupy, grid, values):
    x = cupy.mod(cupy.asarray(grid.x_grid[:, 0, 0])[:, None], 2.0 * cupy.pi)
    y = cupy.mod(cupy.asarray(grid.y_grid[0, :, 0])[None, :], 2.0 * cupy.pi)
    angle = float(np.clip(values.get("auxetic_angle", 60.0), 50.0, 75.0))
    offset = np.pi * np.tan(np.deg2rad(90.0 - angle))
    segments = _segments(offset)
    distances = (
        _periodic_segment_distance(cupy, x, y, start, end)
        for start, end in segments
    )
    field = reduce(cupy.minimum, distances)
    return cupy.broadcast_to(field[:, :, None], grid.x_grid.shape)


def _host_field(cupy, grid, values) -> np.ndarray:
    device_field = _evaluate_auxetic(cupy, grid, values)
    host = cupy.asnumpy(device_field)
    return stabilize_accelerated_auxetic_field(host, grid, values)


def _segments(offset: float):
    lower, upper, half, period = np.pi - offset, np.pi + offset, np.pi, 2.0 * np.pi
    center = (half, half)
    return (
        ((0.0, lower), (0.0, upper)),
        ((0.0, lower), center), ((0.0, upper), center),
        (center, (period, lower)), (center, (period, upper)),
    )


def _periodic_segment_distance(cupy, x, y, start, end):
    distances = (
        _segment_distance(cupy, x + dx, y + dy, start, end)
        for dx in (-2.0 * np.pi, 0.0, 2.0 * np.pi)
        for dy in (-2.0 * np.pi, 0.0, 2.0 * np.pi)
    )
    return reduce(cupy.minimum, distances)


def _segment_distance(cupy, x, y, start, end):
    vx, vy = end[0] - start[0], end[1] - start[1]
    projection = cupy.clip(
        ((x-start[0])*vx + (y-start[1])*vy) / (vx*vx + vy*vy),
        0.0, 1.0,
    )
    dx = x - (start[0] + projection * vx)
    dy = y - (start[1] + projection * vy)
    return cupy.hypot(dx, dy)
