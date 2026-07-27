from __future__ import annotations

from threading import Lock
from typing import Any

import numpy as np

from services.accelerated_lattice_stabilizer import (
    stabilize_accelerated_lattice_field,
)
from services.compute_backend_constants import (
    COMPUTE_BACKEND_OPENCL,
    OPENCL_COMPUTE_BACKEND,
)
from services.lattice_compute_support import supports_accelerated_lattice
from services.lattice_kernel_catalog import (
    LATTICE_STRUCTURE_CODES,
    LATTICE_STRUCTURES,
    research_lattice_edges,
)
from services.model_grid_builder import ModelGrid
from services.opencl_lattice_kernel import (
    OPENCL_LATTICE_KERNEL,
    OPENCL_LATTICE_KERNEL_NAME,
)
from services.result import Result
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY
from services.tpms_signed_field import signed_tpms_field
from services.unit_cell_metric import unit_cell_phase_scales


class OpenClLatticeBackend:
    """Evaluate built-in lattice distance fields on an OpenCL GPU."""

    identifier = COMPUTE_BACKEND_OPENCL
    label = OPENCL_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cl: Any | None = None
        self._context: Any | None = None
        self._queue: Any | None = None
        self._kernel: Any | None = None
        self._lock = Lock()

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact OpenCL lattice implementation."""
        return supports_accelerated_lattice(
            mode, values, family, LATTICE_STRUCTURES,
        )

    def warmup(self) -> Result[str]:
        """Discover an OpenCL GPU and compile the lattice kernel."""
        with self._lock:
            return self._initialize()

    def evaluate_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        """Return an OpenCL-evaluated built-in lattice field."""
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
        """Return an OpenCL lattice field and canonical signed field."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "OpenCL lattice evaluation failed.")
        signed = signed_tpms_field(
            result.value, grid, values, threshold, gap_threshold,
        )
        return Result.ok((result.value, signed))

    def _initialize(self) -> Result[str]:
        if self._kernel is not None:
            return Result.ok("OpenCL lattice backend ready")
        try:
            self._build_runtime()
            return Result.ok("OpenCL lattice backend ready")
        except Exception as error:
            return Result.fail(f"OpenCL lattice initialization failed: {error}")

    def _build_runtime(self) -> None:
        import pyopencl

        self._cl = pyopencl
        device = _first_gpu_device(pyopencl)
        if device is None:
            raise RuntimeError("No OpenCL GPU device is available.")
        self._context = pyopencl.Context([device])
        self._queue = pyopencl.CommandQueue(self._context)
        program = pyopencl.Program(
            self._context, OPENCL_LATTICE_KERNEL,
        ).build()
        self._kernel = pyopencl.Kernel(program, OPENCL_LATTICE_KERNEL_NAME)

    def _evaluate_safely(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        try:
            field = self._evaluate(grid, values)
            return Result.ok(
                stabilize_accelerated_lattice_field(field, grid, values)
            )
        except Exception as error:
            return Result.fail(f"OpenCL lattice evaluation failed: {error}")

    def _evaluate(self, grid: ModelGrid, values: dict[str, Any]) -> np.ndarray:
        axes = _scaled_axes(grid, values)
        output = np.empty(grid.x_grid.shape, dtype=np.float32)
        inputs = tuple(self._input_buffer(axis) for axis in axes)
        output_buffer = self._output_buffer(output.nbytes)
        edges = _edge_array(str(values[TPMS_STRUCTURE_KEY]))
        edge_buffer = self._input_buffer(edges)
        self._run_kernel(
            inputs, output_buffer, output.shape, values, edge_buffer, len(edges),
        )
        self._cl.enqueue_copy(self._queue, output, output_buffer).wait()
        return output

    def _input_buffer(self, values: np.ndarray) -> Any:
        flags = self._cl.mem_flags
        return self._cl.Buffer(
            self._context,
            flags.READ_ONLY | flags.COPY_HOST_PTR,
            hostbuf=np.ascontiguousarray(values, dtype=np.float32),
        )

    def _output_buffer(self, byte_count: int) -> Any:
        return self._cl.Buffer(
            self._context, self._cl.mem_flags.WRITE_ONLY, byte_count,
        )

    def _run_kernel(
        self, inputs, output, shape, values, edges, edge_values,
    ) -> None:
        structure = LATTICE_STRUCTURE_CODES[values[TPMS_STRUCTURE_KEY]]
        self._kernel(
            self._queue, shape, None, *inputs, output,
            np.int32(shape[1]), np.int32(shape[2]), np.int32(structure),
            edges, np.int32(edge_values // 6),
        ).wait()


def _scaled_axes(grid: ModelGrid, values: dict[str, Any]):
    scales = unit_cell_phase_scales(values)
    return (
        grid.x_grid[:, 0, 0] * scales[0],
        grid.y_grid[0, :, 0] * scales[1],
        grid.z_grid[0, 0, :] * scales[2],
    )


def _edge_array(name: str) -> np.ndarray:
    edges = research_lattice_edges(name)
    if not edges:
        return np.zeros(6, dtype=np.float32)
    return np.asarray(edges, dtype=np.float32).reshape(-1)


def _first_gpu_device(opencl: Any) -> Any | None:
    for platform in opencl.get_platforms():
        devices = platform.get_devices(device_type=opencl.device_type.GPU)
        if devices:
            return devices[0]
    return None
