from __future__ import annotations

from services.advanced_porous_spinodal_solver import (
    simulate_cahn_hilliard,
)
from services.cahn_hilliard_compute_request import CahnHilliardComputeRequest
from services.cahn_hilliard_compute_result import CahnHilliardComputeResult
from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_CUDA,
    CPU_STREAMED_COMPUTE_BACKEND,
)
from services.cuda_cahn_hilliard_backend import CudaCahnHilliardBackend


class CahnHilliardComputeService:
    """Select CUDA FFT or preserve the canonical CPU spectral solver."""

    def __init__(self, cuda_backend: CudaCahnHilliardBackend) -> None:
        self._cuda_backend = cuda_backend

    def simulate(
        self, request: CahnHilliardComputeRequest,
    ) -> CahnHilliardComputeResult:
        """Run CUDA when requested and verified, otherwise run CPU."""
        normalized = str(request.preference or COMPUTE_BACKEND_AUTO).lower()
        if normalized in {COMPUTE_BACKEND_AUTO, COMPUTE_BACKEND_CUDA}:
            accelerated = self._cuda_backend.simulate(request)
            if accelerated.is_success and accelerated.value is not None:
                return CahnHilliardComputeResult(
                    *accelerated.value, self._cuda_backend.label,
                )
        return _cpu_result(request)


def _cpu_result(request) -> CahnHilliardComputeResult:
    field, snapshot = simulate_cahn_hilliard(
        request.initial_field, request.lengths, request.settings,
        request.iterations, request.snapshot_step,
        request.progress_callback, request.cancellation_probe,
    )
    return CahnHilliardComputeResult(
        field, snapshot, CPU_STREAMED_COMPUTE_BACKEND,
    )


DEFAULT_CAHN_HILLIARD_COMPUTE_SERVICE = CahnHilliardComputeService(
    CudaCahnHilliardBackend()
)
