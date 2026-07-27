from __future__ import annotations

from threading import Lock
from typing import Any

import numpy as np

from services.compute_backend_constants import (
    COMPUTE_BACKEND_OPENCL,
    OPENCL_COMPUTE_BACKEND,
)
from services.opencl_porous_kernel import OPENCL_POROUS_KERNEL
from services.porous_field_request import PorousFieldRequest
from services.result import Result


POROUS_FIELD_MODES = frozenset({"Voronoi Cell", "Stochastic Foam"})


class OpenClPorousFieldBackend:
    """Evaluate standard porous fields through OpenCL."""

    identifier = COMPUTE_BACKEND_OPENCL
    label = OPENCL_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cl: Any | None = None
        self._context: Any | None = None
        self._queue: Any | None = None
        self._program: Any | None = None
        self._voronoi_kernel: Any | None = None
        self._gaussian_kernel: Any | None = None
        self._lock = Lock()

    def supports(self, mode: str) -> bool:
        """Return whether OpenCL implements the porous mode."""
        return mode in POROUS_FIELD_MODES

    def warmup(self) -> Result[str]:
        """Discover an OpenCL GPU and compile porous kernels."""
        with self._lock:
            return self._initialize()

    def evaluate(self, request: PorousFieldRequest) -> Result[np.ndarray]:
        """Evaluate a standard porous field on OpenCL."""
        with self._lock:
            ready = self._initialize()
            if not ready.is_success:
                return Result.fail(ready.error or "OpenCL runtime is unavailable.")
            try:
                if request.mode == "Voronoi Cell":
                    return Result.ok(self._voronoi(request))
                return Result.ok(self._foam(request))
            except Exception as error:
                return Result.fail(f"OpenCL porous evaluation failed: {error}")

    def _initialize(self) -> Result[str]:
        if self._program is not None:
            return Result.ok("OpenCL porous backend ready")
        try:
            self._build_runtime()
            return Result.ok("OpenCL porous backend ready")
        except Exception as error:
            return Result.fail(f"OpenCL porous initialization failed: {error}")

    def _build_runtime(self) -> None:
        import pyopencl

        self._cl = pyopencl
        device = _first_gpu_device(pyopencl)
        if device is None:
            raise RuntimeError("No OpenCL GPU device is available.")
        self._context = pyopencl.Context([device])
        self._queue = pyopencl.CommandQueue(self._context)
        self._build_program(pyopencl)

    def _build_program(self, opencl) -> None:
        self._program = opencl.Program(
            self._context, OPENCL_POROUS_KERNEL,
        ).build()
        self._voronoi_kernel = opencl.Kernel(self._program, "voronoi_field")
        self._gaussian_kernel = opencl.Kernel(self._program, "gaussian_axis")

    def _voronoi(self, request: PorousFieldRequest) -> np.ndarray:
        coordinates = request.real_coordinates
        if coordinates is None or request.lengths is None:
            raise ValueError("Voronoi coordinates and lengths are required.")
        seeds = _seeds(request.values, request.lengths)
        inputs = tuple(self._input_buffer(axis) for axis in coordinates)
        seed_buffer = self._input_buffer(seeds)
        output = np.empty(request.shape, dtype=np.float32)
        output_buffer = self._output_buffer(output.nbytes)
        self._voronoi_kernel(
            self._queue, (output.size,), None, *inputs, seed_buffer,
            output_buffer, np.int32(len(seeds)),
        ).wait()
        self._cl.enqueue_copy(self._queue, output, output_buffer).wait()
        return output

    def _foam(self, request: PorousFieldRequest) -> np.ndarray:
        rng = np.random.default_rng(int(request.values.get("random_seed", 42)))
        noise = rng.standard_normal(request.shape, dtype=np.float32)
        sigma = max(float(request.values.get("foam_sigma", 1.6)), 0.25)
        weights = _gaussian_weights(sigma)
        source = self._read_write_input_buffer(noise)
        target = self._output_buffer(noise.nbytes)
        for axis in range(3):
            self._gaussian_pass(
                source, target, weights, request.shape, axis, noise.size,
            )
            source, target = target, source
        output = np.empty(request.shape, dtype=np.float32)
        self._cl.enqueue_copy(self._queue, output, source).wait()
        return _normalized(output)

    def _gaussian_pass(
        self, source, target, weights, shape, axis, size,
    ) -> None:
        radius = len(weights) // 2
        self._gaussian_kernel(
            self._queue, (size,), None, source, target,
            self._input_buffer(weights), np.int32(radius),
            *(np.int32(value) for value in shape), np.int32(axis),
        ).wait()

    def _input_buffer(self, values: np.ndarray) -> Any:
        flags = self._cl.mem_flags
        return self._cl.Buffer(
            self._context, flags.READ_ONLY | flags.COPY_HOST_PTR,
            hostbuf=np.ascontiguousarray(values, dtype=np.float32),
        )

    def _output_buffer(self, byte_count: int) -> Any:
        return self._cl.Buffer(
            self._context, self._cl.mem_flags.READ_WRITE, byte_count,
        )

    def _read_write_input_buffer(self, values: np.ndarray) -> Any:
        flags = self._cl.mem_flags
        return self._cl.Buffer(
            self._context, flags.READ_WRITE | flags.COPY_HOST_PTR,
            hostbuf=np.ascontiguousarray(values, dtype=np.float32),
        )


def _seeds(values, lengths) -> np.ndarray:
    rng = np.random.default_rng(int(values.get("random_seed", 42)))
    count = int(values.get("seed_count", 24))
    return rng.random((count, 3), dtype=np.float32) * np.asarray(
        lengths, dtype=np.float32,
    )


def _gaussian_weights(sigma: float) -> np.ndarray:
    radius = int(4.0 * sigma + 0.5)
    offsets = np.arange(-radius, radius + 1, dtype=np.float64)
    weights = np.exp(-0.5 / (sigma * sigma) * offsets ** 2)
    return np.asarray(weights / weights.sum(), dtype=np.float32)


def _normalized(field: np.ndarray) -> np.ndarray:
    result = np.asarray(field, dtype=np.float32)
    result -= float(np.mean(result))
    deviation = float(np.std(result))
    if deviation > 1e-8:
        result /= deviation
    return result


def _first_gpu_device(opencl: Any) -> Any | None:
    for platform in opencl.get_platforms():
        devices = platform.get_devices(device_type=opencl.device_type.GPU)
        if devices:
            return devices[0]
    return None
