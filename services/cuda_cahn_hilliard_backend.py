from __future__ import annotations

import numpy as np

from services.cahn_hilliard_compute_request import CahnHilliardComputeRequest
from services.compute_backend_constants import CUDA_COMPUTE_BACKEND
from services.result import Result


class CudaCahnHilliardBackend:
    """Evolve periodic Cahn-Hilliard fields through CuPy FFT."""

    label = CUDA_COMPUTE_BACKEND

    def __init__(self) -> None:
        self._cupy = None

    def warmup(self) -> Result[str]:
        """Initialize CUDA and validate FFT execution."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            runtime.value.fft.fftn(runtime.value.zeros((2, 2, 2)))
            runtime.value.cuda.Stream.null.synchronize()
            return Result.ok("CUDA Cahn-Hilliard backend ready")
        except Exception as error:
            return Result.fail(f"CUDA FFT warmup failed: {error}")

    def simulate(
        self, request: CahnHilliardComputeRequest,
    ) -> Result[tuple[np.ndarray, np.ndarray | None]]:
        """Run the stabilized spectral solver on CUDA."""
        runtime = self._runtime()
        if not runtime.is_success or runtime.value is None:
            return Result.fail(runtime.error or "CUDA runtime is unavailable.")
        try:
            return Result.ok(_simulate(runtime.value, request))
        except Exception as error:
            return Result.fail(f"CUDA Cahn-Hilliard simulation failed: {error}")

    def _runtime(self):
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


def _simulate(cupy, request):
    field = cupy.asarray(request.initial_field, dtype=cupy.float64)
    wave_number_squared = _wave_number_squared(
        cupy, field.shape, request.lengths,
    )
    snapshot = None
    for step in range(1, request.iterations + 1):
        if request.cancellation_probe is not None:
            request.cancellation_probe()
        field = _advance(cupy, field, wave_number_squared, request.settings)
        if request.progress_callback is not None:
            request.progress_callback(step, request.iterations)
        if step == request.snapshot_step:
            snapshot = cupy.asnumpy(field)
    return cupy.asnumpy(field), snapshot


def _advance(cupy, field, wave_number_squared, settings):
    spectrum = cupy.fft.fftn(field)
    chemical_bulk = cupy.fft.fftn(field ** 3 - field)
    scale = settings.time_step * settings.mobility * wave_number_squared
    curvature = 0.5 * cupy.max(cupy.abs(3.0 * field ** 2 - 1.0))
    stabilization = cupy.maximum(settings.stabilization, curvature)
    numerator = spectrum - scale * (chemical_bulk - stabilization * spectrum)
    denominator = 1.0 + scale * (
        stabilization + settings.epsilon ** 2 * wave_number_squared
    )
    return cupy.fft.ifftn(numerator / denominator).real


def _wave_number_squared(cupy, shape, lengths):
    result = cupy.zeros(shape, dtype=cupy.float64)
    for axis, (size, length) in enumerate(zip(shape, lengths)):
        reshape = [1] * len(shape)
        reshape[axis] = size
        frequencies = cupy.fft.fftfreq(size, d=length / size)
        result += (2.0 * cupy.pi * frequencies).reshape(reshape) ** 2
    return result
