from __future__ import annotations

from constants import MODEL_FIELD_BACKEND_RUST
from core.porous import stochastic_foam_field, voronoi_distance_field_with_backend
from core.tiled_generation_context import tiled_generation_state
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
        tiled = tiled_generation_state()
        if tiled is not None and request.mode == "Stochastic Foam":
            return _cpu_field(request)
        backend = self._selector.select(request.mode, request.values)
        if backend is not None:
            result = backend.evaluate(request)
            if result.is_success and result.value is not None:
                return PorousFieldResult(result.value, backend.label)
        return _cpu_field(request, native=getattr(tiled, "porous_tile_generator", None) is not None)


def _cpu_field(request: PorousFieldRequest, *, native=False) -> PorousFieldResult:
    if request.mode == "Stochastic Foam":
        field = stochastic_foam_field(
            request.shape,
            request.values.get("foam_sigma", 1.6),
            request.values.get("random_seed", 42),
        )
        return PorousFieldResult(field, CPU_STREAMED_COMPUTE_BACKEND)
    if request.real_coordinates is None or request.lengths is None:
        raise ValueError("Voronoi coordinates and lengths are required.")
    field, used_rust = voronoi_distance_field_with_backend(
        *request.real_coordinates, request.lengths,
        request.values.get("seed_count", 24),
        request.values.get("random_seed", 42),
        native=native,
    )
    label = MODEL_FIELD_BACKEND_RUST if used_rust else CPU_STREAMED_COMPUTE_BACKEND
    return PorousFieldResult(field, label)

