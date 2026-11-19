from __future__ import annotations

from typing import Any

import numpy as np

from services.accelerated_field_stabilizer import (
    accelerated_field_shell_slices,
    stabilize_accelerated_field,
)
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    CUDA_COMPUTE_BACKEND,
)
from services.cuda_compute_constants import (
    CUDA_GRADIENT_KERNEL,
    CUDA_GRADIENT_KERNEL_NAME,
    CUDA_THREADS_PER_BLOCK,
)
from services.tpms_kernel_catalog import TPMS_STRUCTURE_CODES, TPMS_STRUCTURES
from services.cuda_tpms_kernel_source import CUDA_TPMS_KERNEL, CUDA_TPMS_KERNEL_NAME
from services.cuda_marching_cubes import extract_cuda_isosurface
from services.cuda_marching_cubes_constants import CUDA_SURFACE_WARMUP_GRID_SIZE
from services.cuda_surface_geometry import (
    grid_spacing,
    padded_origin,
    padded_signed_field,
)
from services.gradient_density_field import (
    CartesianGradientParameters,
    build_cartesian_gradient_field_from_parameters,
    build_cartesian_gradient_signed_field,
    effective_middle_thresholds,
)
from services.model_grid_builder import ModelGrid
from services.result import Result
from services.surface_compute_request import SurfaceComputeRequest
from services.surface_compute_result import SurfaceComputeResult
from services.tpms_morphology import (
    TPMS_PHASE_B,
    TPMS_SHEET,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)
from services.tpms_compute_support import supports_accelerated_tpms
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY
from services.tpms_signed_field import signed_tpms_field


class CudaTpmsBackend:
    """Evaluate supported streamed TPMS slabs on a CUDA device through CuPy."""

    identifier = COMPUTE_BACKEND_CUDA
    label = CUDA_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cupy: Any | None = None
        self._kernel: Any | None = None
        self._gradient_kernel_instance: Any | None = None

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether the request has an exact CUDA field implementation."""
        structures = {"Gyroid"} if mode == "Gradient" else TPMS_STRUCTURES
        return supports_accelerated_tpms(mode, values, family, structures)

    def warmup(self) -> Result[str]:
        """Compile and execute the CUDA Gyroid kernel before the first request."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            axis = runtime.value.zeros(1, dtype=runtime.value.float32)
            output = runtime.value.empty(1, dtype=runtime.value.float32)
            kernel = self._tpms_kernel(runtime.value)
            kernel((1,), (1,), (axis, axis, axis, output, 1, 1, 1, 0))
            surface_ready = _warm_surface_runtime(runtime.value)
            if not surface_ready.is_success:
                return Result.fail(surface_ready.error or "CUDA surface warmup failed.")
            runtime.value.cuda.Stream.null.synchronize()
            return Result.ok("CUDA field backend ready")
        except Exception as error:
            return Result.fail(f"CUDA warmup failed: {error}")

    def evaluate_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        """Return a CUDA-evaluated TPMS field copied to host memory."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            field = self._evaluate(runtime.value, grid, values)
            host = runtime.value.asnumpy(field)
            return Result.ok(stabilize_accelerated_field(host, grid, values))
        except Exception as error:
            return Result.fail(f"CUDA field evaluation failed: {error}")

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Return CUDA field and signed morphology arrays for CPU triangulation."""
        result = self.evaluate_field(grid, values)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "CUDA field evaluation failed.")
        signed = signed_tpms_field(
            result.value, grid, values, threshold, gap_threshold,
        )
        return Result.ok((result.value, signed))

    def evaluate_surface(
        self,
        request: SurfaceComputeRequest,
    ) -> Result[SurfaceComputeResult]:
        """Keep TPMS fields on CUDA until the final mesh is extracted."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            return self._evaluate_surface(runtime.value, request)
        except Exception as error:
            return Result.fail(f"CUDA surface evaluation failed: {error}")

    def evaluate_cartesian_gradient_signed_field(
        self, grid: ModelGrid,
        values: dict[str, Any],
        parameters: CartesianGradientParameters,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Evaluate Gyroid and Cartesian Gradient signed values on CUDA."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            return self._gradient_host_result(
                runtime.value, grid, values, parameters,
            )
        except Exception as error:
            return Result.fail(f"CUDA Gradient evaluation failed: {error}")

    def _gradient_host_result(
        self, cupy, grid, values, parameters,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        device_field, device_signed = self._evaluate_gradient(
            cupy, grid, values, parameters,
        )
        field = stabilize_accelerated_field(
            cupy.asnumpy(device_field), grid, values,
        )
        signed = _stabilized_gradient_signed(
            cupy.asnumpy(device_signed), field, grid, values, parameters,
        )
        return Result.ok((field, signed))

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

    def _evaluate(
        self,
        cupy: Any,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Any:
        axes = _phase_axes(grid)
        device_axes = tuple(cupy.asarray(axis) for axis in axes)
        output = cupy.empty(grid.x_grid.shape, dtype=cupy.float32)
        kernel = self._tpms_kernel(cupy)
        blocks = (output.size + CUDA_THREADS_PER_BLOCK - 1) // CUDA_THREADS_PER_BLOCK
        structure = TPMS_STRUCTURE_CODES[values[TPMS_STRUCTURE_KEY]]
        arguments = (*device_axes, output, *output.shape, np.int32(structure))
        kernel((blocks,), (CUDA_THREADS_PER_BLOCK,), arguments)
        return output

    def _evaluate_surface(
        self,
        cupy: Any,
        request: SurfaceComputeRequest,
    ) -> Result[SurfaceComputeResult]:
        field = self._evaluate(cupy, request.grid, request.values)
        signed = _signed_cuda(
            cupy, field, request.grid, request.values,
            request.threshold, request.gap_threshold,
        )
        mesh = _device_surface_mesh(cupy, signed, request)
        if not mesh.is_success or mesh.value is None:
            return Result.fail(mesh.error or "CUDA mesh extraction failed.")
        return Result.ok(_surface_result(cupy, field, signed, request, mesh.value))

    def _tpms_kernel(self, cupy: Any) -> Any:
        if self._kernel is None:
            self._kernel = cupy.RawKernel(
                CUDA_TPMS_KERNEL, CUDA_TPMS_KERNEL_NAME,
            )
        return self._kernel

    def _evaluate_gradient(
        self,
        cupy: Any,
        grid: ModelGrid,
        values: dict[str, Any],
        parameters: CartesianGradientParameters,
    ) -> tuple[Any, Any]:
        inputs = _gradient_device_inputs(cupy, grid, parameters)
        outputs = _gradient_outputs(cupy, grid.x_grid.shape)
        blocks = (outputs[0].size + CUDA_THREADS_PER_BLOCK - 1) // CUDA_THREADS_PER_BLOCK
        self._gradient_kernel(cupy)(
            (blocks,), (CUDA_THREADS_PER_BLOCK,),
            (*inputs, *outputs, *outputs[0].shape, *_morphology_codes(values)),
        )
        return outputs

    def _gradient_kernel(self, cupy: Any) -> Any:
        if self._gradient_kernel_instance is None:
            self._gradient_kernel_instance = cupy.RawKernel(
                CUDA_GRADIENT_KERNEL, CUDA_GRADIENT_KERNEL_NAME,
            )
        return self._gradient_kernel_instance


def _phase_axes(grid: ModelGrid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.ascontiguousarray(grid.x_grid[:, 0, 0], dtype=np.float32),
        np.ascontiguousarray(grid.y_grid[0, :, 0], dtype=np.float32),
        np.ascontiguousarray(grid.z_grid[0, 0, :], dtype=np.float32),
    )


def _signed_cuda(
    cupy: Any,
    field: Any,
    grid: ModelGrid,
    values: dict[str, Any],
    threshold: float,
    gap_threshold: float | None,
) -> Any:
    morphology = normalized_tpms_morphology(values)
    phase = normalized_tpms_solid_phase(values)
    signed = cupy.abs(field) - threshold if morphology == TPMS_SHEET else _solid_cuda(field, threshold, phase)
    if gap_threshold is not None:
        signed = cupy.maximum(signed, gap_threshold - cupy.abs(field))
    return cupy.maximum(signed, cupy.asarray(grid.boundary_field))


def _solid_cuda(field: Any, threshold: float, phase: str) -> Any:
    return threshold - field if phase == TPMS_PHASE_B else field - threshold


def _warm_surface_runtime(cupy: Any) -> Result[tuple[np.ndarray, np.ndarray]]:
    size = CUDA_SURFACE_WARMUP_GRID_SIZE
    axis = cupy.arange(size, dtype=cupy.float32)
    signed = cupy.broadcast_to(
        axis[None, None, :] - np.float32((size - 1) / 2),
        (size, size, size),
    ).copy()
    return extract_cuda_isosurface(
        cupy, signed, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0),
    )


def _device_surface_mesh(cupy, signed, request):
    spacing = grid_spacing(request.grid)
    origin = padded_origin(request.grid, request.seal_flags, spacing)
    padded = padded_signed_field(cupy, signed, request.seal_flags)
    result = extract_cuda_isosurface(cupy, padded, origin, spacing)
    if not result.is_success or result.value is None:
        return result
    return result


def _surface_result(cupy, field, signed, request, mesh):
    sample = _device_field_sample(cupy, field, request.sample_indices)
    owned = request.owned_slices
    owned_mask = request.grid.mask[owned]
    device_mask = cupy.asarray(owned_mask)
    solid = int(cupy.count_nonzero((signed[owned] <= 0.0) & device_mask).get())
    base = None
    if request.capture_base_section:
        base = cupy.asnumpy(signed[owned[0], owned[1], owned[2].start])
    return SurfaceComputeResult(
        *mesh, sample, solid, int(np.count_nonzero(owned_mask)),
        base,
    )


def _device_field_sample(cupy, field, indices) -> np.ndarray:
    if any(index.size == 0 for index in indices):
        return np.empty(tuple(index.size for index in indices), np.float32)
    device_indices = tuple(cupy.asarray(index) for index in indices)
    return cupy.asnumpy(field[cupy.ix_(*device_indices)])


def _gradient_device_inputs(
    cupy: Any,
    grid: ModelGrid,
    parameters: CartesianGradientParameters,
) -> tuple[Any, ...]:
    arrays = (
        *_phase_axes(grid),
        *parameters.normalized_axes,
        parameters.start_thresholds,
        effective_middle_thresholds(parameters),
        parameters.end_thresholds,
        parameters.active_axes.astype(np.int32),
        grid.boundary_field,
    )
    return tuple(cupy.asarray(value) for value in arrays)


def _gradient_outputs(cupy: Any, shape: tuple[int, ...]) -> tuple[Any, Any]:
    return tuple(cupy.empty(shape, dtype=cupy.float32) for _ in range(2))


def _morphology_codes(values: dict[str, Any]) -> tuple[np.int32, np.int32]:
    morphology = normalized_tpms_morphology(values)
    phase = normalized_tpms_solid_phase(values)
    return np.int32(morphology == TPMS_SHEET), np.int32(phase == TPMS_PHASE_B)


def _stabilized_gradient_signed(
    signed: np.ndarray,
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, Any],
    parameters: CartesianGradientParameters,
) -> np.ndarray:
    for index in accelerated_field_shell_slices(field.shape):
        shell = _gradient_signed_shell(
            field, grid, values, parameters, index,
        )
        if shell is None:
            return _gradient_signed_fallback(field, grid, values, parameters)
        signed[index] = shell
    return signed


def _gradient_signed_shell(field, grid, values, parameters, index):
    sliced = _sliced_gradient_parameters(parameters, index)
    return build_cartesian_gradient_signed_field(
        field[index],
        grid.boundary_field[index],
        sliced,
        normalized_tpms_morphology(values),
        normalized_tpms_solid_phase(values),
    )


def _sliced_gradient_parameters(
    parameters: CartesianGradientParameters,
    index: tuple[slice, ...],
) -> CartesianGradientParameters:
    axes = tuple(
        axis[index[axis_index]]
        for axis_index, axis in enumerate(parameters.normalized_axes)
    )
    return CartesianGradientParameters(
        axes,
        parameters.start_thresholds,
        parameters.end_thresholds,
        parameters.active_axes,
        parameters.middle_thresholds,
    )


def _gradient_signed_fallback(
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, Any],
    parameters: CartesianGradientParameters,
) -> np.ndarray:
    threshold = build_cartesian_gradient_field_from_parameters(parameters)
    return signed_tpms_field(field, grid, values, threshold, None)
