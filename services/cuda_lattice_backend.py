from __future__ import annotations

from functools import reduce
from typing import Any

import numpy as np

from services.accelerated_lattice_stabilizer import (
    stabilize_accelerated_lattice_field,
)
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    CUDA_COMPUTE_BACKEND,
)
from services.lattice_compute_support import supports_accelerated_lattice
from services.lattice_kernel_catalog import (
    LATTICE_STRUCTURES,
    research_lattice_edges,
)
from services.model_grid_builder import ModelGrid
from services.result import Result
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY
from services.tpms_signed_field import signed_tpms_field
from services.unit_cell_metric import unit_cell_phase_scales


class CudaLatticeBackend:
    """Evaluate built-in lattice distance fields on a CUDA device."""

    identifier = COMPUTE_BACKEND_CUDA
    label = CUDA_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cupy: Any | None = None

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact CUDA lattice implementation."""
        return supports_accelerated_lattice(
            mode, values, family, LATTICE_STRUCTURES,
        )

    def warmup(self) -> Result[str]:
        """Initialize CUDA and execute a minimal lattice operation."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            runtime.value.sqrt(runtime.value.ones(1)).get()
            return Result.ok("CUDA lattice backend ready")
        except Exception as error:
            return Result.fail(f"CUDA lattice warmup failed: {error}")

    def evaluate_field(self, grid: ModelGrid, values: dict[str, Any]) -> Result[np.ndarray]:
        """Return a CUDA-evaluated built-in lattice field."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            return Result.ok(_host_field(runtime.value, grid, values))
        except Exception as error:
            return Result.fail(f"CUDA lattice evaluation failed: {error}")

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Return a CUDA lattice field and canonical signed field."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "CUDA lattice evaluation failed.")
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


def _evaluate_lattice(cupy, grid, values):
    axes = _scaled_axes(cupy, grid, values)
    name = str(values[TPMS_STRUCTURE_KEY])
    if name == "BCC":
        return _bcc_distance(cupy, *axes)
    if name == "FCC":
        return _fcc_distance(cupy, *axes)
    if name == "Octet Truss":
        return cupy.minimum(
            _bcc_distance(cupy, *axes), _fcc_distance(cupy, *axes),
        )
    if name == "Cubic":
        return _cubic_distance(cupy, *axes)
    return _research_distance(cupy, axes, research_lattice_edges(name))


def _host_field(cupy, grid, values) -> np.ndarray:
    device_field = _evaluate_lattice(cupy, grid, values)
    host = cupy.asnumpy(device_field)
    return stabilize_accelerated_lattice_field(host, grid, values)


def _scaled_axes(cupy, grid, values):
    scales = unit_cell_phase_scales(values)
    return (
        cupy.asarray(grid.x_grid[:, 0, 0])[:, None, None] * scales[0],
        cupy.asarray(grid.y_grid[0, :, 0])[None, :, None] * scales[1],
        cupy.asarray(grid.z_grid[0, 0, :])[None, None, :] * scales[2],
    )


def _wrapped(cupy, value):
    return cupy.mod(value + cupy.pi, 2.0 * cupy.pi) - cupy.pi


def _bcc_distance(cupy, x, y, z):
    xc, yc, zc = x - cupy.pi, y - cupy.pi, z - cupy.pi
    distances = (
        _bcc_pair(cupy, xc - yc, xc - zc),
        _bcc_pair(cupy, xc + yc, xc + zc),
        _bcc_pair(cupy, xc + yc, xc - zc),
        _bcc_pair(cupy, xc - yc, xc + zc),
    )
    return cupy.sqrt(reduce(cupy.minimum, distances))


def _bcc_pair(cupy, first, second):
    a, b = _wrapped(cupy, first), _wrapped(cupy, second)
    return 2.0 * (a * a - a * b + b * b) / 3.0


def _fcc_distance(cupy, x, y, z):
    distances = (
        _fcc_pair(cupy, x - y, z), _fcc_pair(cupy, x + y, z),
        _fcc_pair(cupy, x - z, y), _fcc_pair(cupy, x + z, y),
        _fcc_pair(cupy, y - z, x), _fcc_pair(cupy, y + z, x),
    )
    return cupy.sqrt(reduce(cupy.minimum, distances))


def _fcc_pair(cupy, first, second):
    return _wrapped(cupy, first) ** 2 / 2.0 + _wrapped(cupy, second) ** 2


def _cubic_distance(cupy, x, y, z):
    distances = (
        _cubic_pair(cupy, y, z),
        _cubic_pair(cupy, x, z),
        _cubic_pair(cupy, x, y),
    )
    minimum = cupy.minimum(cupy.minimum(distances[0], distances[1]), distances[2])
    return cupy.sqrt(minimum)


def _cubic_pair(cupy, first, second):
    return _wrapped(cupy, first) ** 2 + _wrapped(cupy, second) ** 2


def _research_distance(cupy, axes, edges):
    points = tuple(cupy.mod(axis, 2.0 * cupy.pi) / (2.0 * cupy.pi) for axis in axes)
    minimum = cupy.full(
        tuple(max(point.shape[index] for point in points) for index in range(3)),
        cupy.inf,
        dtype=cupy.float32,
    )
    for start, end in edges:
        minimum = cupy.minimum(
            minimum, _segment_distance_squared(cupy, points, start, end),
        )
    return cupy.sqrt(minimum) * (2.0 * cupy.pi)


def _segment_distance_squared(cupy, points, start, end):
    midpoint = tuple((start[i] + end[i]) * 0.5 for i in range(3))
    shift = tuple(cupy.rint(points[i] - midpoint[i]) for i in range(3))
    shifted_start = tuple(start[i] + shift[i] for i in range(3))
    direction = tuple(end[i] - start[i] for i in range(3))
    length_squared = sum(value * value for value in direction)
    projection = sum(
        (points[i] - shifted_start[i]) * direction[i] for i in range(3)
    )
    parameter = cupy.clip(projection / length_squared, 0.0, 1.0)
    return sum(
        (points[i] - shifted_start[i] - parameter * direction[i]) ** 2
        for i in range(3)
    )
