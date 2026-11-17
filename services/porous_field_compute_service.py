from __future__ import annotations

from core.porous import stochastic_foam_field, voronoi_distance_field
from services.compute_backend_constants import CPU_STREAMED_COMPUTE_BACKEND
from services.porous_field_backend_selector import PorousFieldBackendSelector
from services.porous_field_request import PorousFieldRequest
from services.porous_field_result import PorousFieldResult


class PorousFieldComputeService:
    """Evaluate standard porous fields with verified GPU fallback."""

    def __init__(self, selector: PorousFieldBackendSelector) -> None:
        self._selector = selector

    def evaluate(self, request: PorousFieldRequest) -> PorousFieldResult:
        """Evaluate through the selected backend and fall back to CPU."""
        from core.tiled_generation_context import tiled_generation_state

        if tiled_generation_state() is not None and request.mode == "Stochastic Foam":
            return PorousFieldResult(_cpu_field(request),CPU_STREAMED_COMPUTE_BACKEND)
        backend = self._selector.select(request.mode, request.values)
        if backend is not None:
            result = backend.evaluate(request)
            if result.is_success and result.value is not None:
                return PorousFieldResult(result.value, backend.label)
        return PorousFieldResult(_cpu_field(request), CPU_STREAMED_COMPUTE_BACKEND)


def _cpu_field(request: PorousFieldRequest):
    if request.mode == "Stochastic Foam":
        return stochastic_foam_field(
            request.shape,
            request.values.get("foam_sigma", 1.6),
            request.values.get("random_seed", 42),
        )
    if request.real_coordinates is None or request.lengths is None:
        raise ValueError("Voronoi coordinates and lengths are required.")
    return voronoi_distance_field(
        *request.real_coordinates, request.lengths,
        request.values.get("seed_count", 24),
        request.values.get("random_seed", 42),
    )

