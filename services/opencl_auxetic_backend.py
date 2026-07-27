from __future__ import annotations

from threading import Lock
from typing import Any

import numpy as np

from services.accelerated_auxetic_stabilizer import (
    stabilize_accelerated_auxetic_field,
)
from services.auxetic_compute_support import supports_accelerated_auxetic
from services.compute_backend_constants import (
    COMPUTE_BACKEND_OPENCL,
    OPENCL_COMPUTE_BACKEND,
)
from services.model_grid_builder import ModelGrid
from services.opencl_auxetic_kernel import (
    OPENCL_AUXETIC_KERNEL,
    OPENCL_AUXETIC_KERNEL_NAME,
)
from services.result import Result
from services.tpms_signed_field import signed_tpms_field


class OpenClAuxeticBackend:
    """Evaluate the re-entrant honeycomb distance field on OpenCL."""

    identifier = COMPUTE_BACKEND_OPENCL
    label = OPENCL_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cl: Any | None = None
        self._context: Any | None = None
        self._queue: Any | None = None
        self._kernel: Any | None = None
        self._lock = Lock()

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact OpenCL auxetic implementation."""
        return supports_accelerated_auxetic(mode, values, family)

    def warmup(self) -> Result[str]:
        """Discover an OpenCL GPU and compile the auxetic kernel."""
        with self._lock:
            return self._initialize()

    def evaluate_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        """Return an OpenCL-evaluated re-entrant honeycomb field."""
        with self._lock:
            ready = self._initialize()
            if not ready.is_success:
                return Result.fail(ready.error or "OpenCL runtime is unavailable.")
            return self._evaluate_safely(grid, values)

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Return an OpenCL auxetic field and canonical signed field."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "OpenCL auxetic evaluation failed.")
        signed = signed_tpms_field(
            result.value, grid, values, threshold, gap_threshold,
        )
        return Result.ok((result.value, signed))

    def _initialize(self) -> Result[str]:
        if self._kernel is not None:
            return Result.ok("OpenCL auxetic backend ready")
        try:
            self._build_runtime()
            return Result.ok("OpenCL auxetic backend ready")
        except Exception as error:
            return Result.fail(f"OpenCL auxetic initialization failed: {error}")

    def _build_runtime(self) -> None:
        import pyopencl

        self._cl = pyopencl
        device = _first_gpu_device(pyopencl)
        if device is None:
            raise RuntimeError("No OpenCL GPU device is available.")
        self._context = pyopencl.Context([device])
        self._queue = pyopencl.CommandQueue(self._context)
        program = pyopencl.Program(
            self._context, OPENCL_AUXETIC_KERNEL,
        ).build()
        self._kernel = pyopencl.Kernel(program, OPENCL_AUXETIC_KERNEL_NAME)

    def _evaluate_safely(self, grid, values) -> Result[np.ndarray]:
        try:
            field = self._evaluate(grid, values)
            return Result.ok(
                stabilize_accelerated_auxetic_field(field, grid, values)
            )
        except Exception as error:
            return Result.fail(f"OpenCL auxetic evaluation failed: {error}")

    def _evaluate(self, grid: ModelGrid, values: dict[str, Any]) -> np.ndarray:
        output = np.empty(grid.x_grid.shape, dtype=np.float32)
        x_buffer = self._input_buffer(grid.x_grid[:, 0, 0])
        y_buffer = self._input_buffer(grid.y_grid[0, :, 0])
        output_buffer = self._output_buffer(output.nbytes)
        self._kernel(
            self._queue, output.shape, None, x_buffer, y_buffer, output_buffer,
            np.int32(output.shape[1]), np.int32(output.shape[2]),
            np.float32(values.get("auxetic_angle", 60.0)),
        ).wait()
        self._cl.enqueue_copy(self._queue, output, output_buffer).wait()
        return output

    def _input_buffer(self, values: np.ndarray) -> Any:
        flags = self._cl.mem_flags
        return self._cl.Buffer(
            self._context, flags.READ_ONLY | flags.COPY_HOST_PTR,
            hostbuf=np.ascontiguousarray(values, dtype=np.float32),
        )

    def _output_buffer(self, byte_count: int) -> Any:
        return self._cl.Buffer(
            self._context, self._cl.mem_flags.WRITE_ONLY, byte_count,
        )


def _first_gpu_device(opencl: Any) -> Any | None:
    for platform in opencl.get_platforms():
        devices = platform.get_devices(device_type=opencl.device_type.GPU)
        if devices:
            return devices[0]
    return None

