from __future__ import annotations

from typing import Protocol, runtime_checkable

from services.result import Result
from services.surface_compute_request import SurfaceComputeRequest
from services.surface_compute_result import SurfaceComputeResult


@runtime_checkable
class SurfaceComputeBackend(Protocol):
    """Contract for backends that extract an isosurface on the device."""

    def evaluate_surface(
        self,
        request: SurfaceComputeRequest,
    ) -> Result[SurfaceComputeResult]:
        """Return a device-extracted mesh, samples, and volume counters."""
        ...
