from __future__ import annotations

from threading import Lock
from typing import Any

import numpy as np

from services.accelerated_field_stabilizer import stabilize_accelerated_field
from services.compute_backend_constants import (
    COMPUTE_BACKEND_OPENCL,
    OPENCL_COMPUTE_BACKEND,
)
from services.model_grid_builder import ModelGrid
from services.opencl_compute_constants import (
    OPENCL_KERNEL_NAME,
    OPENCL_TPMS_KERNEL,
    OPENCL_TPMS_STRUCTURES,
)
from services.result import Result
from services.tpms_compute_support import supports_accelerated_tpms
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY
from services.tpms_kernel_catalog import TPMS_STRUCTURE_CODES
from services.tpms_signed_field import signed_tpms_field


class OpenClTpmsBackend:
    """Evaluate supported streamed TPMS slabs on an OpenCL GPU."""

    identifier = COMPUTE_BACKEND_OPENCL
    label = OPENCL_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cl: Any | None = None
        self._context: Any | None = None
        self._queue: Any | None = None
        self._program: Any | None = None
        self._kernel: Any | None = None
        self._lock = Lock()

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact OpenCL implementation."""
        return supports_accelerated_tpms(
            mode, values, family, OPENCL_TPMS_STRUCTURES,
        )

    def warmup(self) -> Result[str]:
        """Discover a GPU device and compile the OpenCL Gyroid kernel."""
        with self._lock:
            return self._initialize()

    def evaluate_field(
        self,
        grid: ModelGrid,
        _values: dict[str, Any],
    ) -> Result[np.ndarray]:
        """Return an OpenCL-evaluated Gyroid field copied to host memory."""
        with self._lock:
            ready = self._initialize()
            if not ready.is_success:
                return Result.fail(ready.error or "OpenCL runtime is unavailable.")
            return self._evaluate_safely(grid, _values)

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Return OpenCL field and CPU signed morphology arrays."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "OpenCL field evaluation failed.")
        signed = signed_tpms_field(
            result.value, grid, values, threshold, gap_threshold,
        )
        return Result.ok((result.value, signed))

    def _initialize(self) -> Result[str]:
        if self._program is not None:
            return Result.ok("OpenCL field backend ready")
        try:
            self._build_runtime()
            return Result.ok("OpenCL field backend ready")
        except Exception as error:
            return Result.fail(f"OpenCL initialization failed: {error}")

    def _build_runtime(self) -> None:
        import pyopencl

        self._cl = pyopencl
        device = _first_gpu_device(self._cl)
        if device is None:
            raise RuntimeError("No OpenCL GPU device is available.")
        self._context = self._cl.Context([device])
        self._queue = self._cl.CommandQueue(self._context)
        self._program = self._cl.Program(
            self._context, OPENCL_TPMS_KERNEL,
        ).build()
        self._kernel = self._cl.Kernel(
            self._program, OPENCL_KERNEL_NAME,
        )

    def _evaluate_safely(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        try:
            return Result.ok(self._evaluate(grid, values))
        except Exception as error:
            return Result.fail(f"OpenCL field evaluation failed: {error}")

    def _evaluate(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> np.ndarray:
        axes = _phase_axes(grid)
        output = np.empty(grid.x_grid.shape, dtype=np.float32)
        buffers = tuple(self._input_buffer(axis) for axis in axes)
        output_buffer = self._output_buffer(output.nbytes)
        structure = TPMS_STRUCTURE_CODES[values[TPMS_STRUCTURE_KEY]]
        self._run_kernel(buffers, output_buffer, output.shape, structure)
        self._cl.enqueue_copy(self._queue, output, output_buffer).wait()
        return stabilize_accelerated_field(output, grid, values)

    def _input_buffer(self, values: np.ndarray) -> Any:
        flags = self._cl.mem_flags
        return self._cl.Buffer(
            self._context,
            flags.READ_ONLY | flags.COPY_HOST_PTR,
            hostbuf=values,
        )

    def _output_buffer(self, byte_count: int) -> Any:
        return self._cl.Buffer(
            self._context,
            self._cl.mem_flags.WRITE_ONLY,
            byte_count,
        )

    def _run_kernel(
        self,
        buffers: tuple[Any, Any, Any],
        output_buffer: Any,
        shape: tuple[int, ...],
        structure: int,
    ) -> None:
        self._kernel(
            self._queue, shape, None, *buffers, output_buffer,
            np.int32(shape[1]), np.int32(shape[2]),
            np.int32(structure),
        ).wait()


def _first_gpu_device(opencl: Any) -> Any | None:
    for platform in opencl.get_platforms():
        devices = platform.get_devices(device_type=opencl.device_type.GPU)
        if devices:
            return devices[0]
    return None


def _phase_axes(grid: ModelGrid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.ascontiguousarray(grid.x_grid[:, 0, 0], dtype=np.float32),
        np.ascontiguousarray(grid.y_grid[0, :, 0], dtype=np.float32),
        np.ascontiguousarray(grid.z_grid[0, 0, :], dtype=np.float32),
    )
