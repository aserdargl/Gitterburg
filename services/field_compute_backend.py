from __future__ import annotations

from typing import Any, Protocol

import numpy as np

from services.model_grid_builder import ModelGrid
from services.result import Result


class FieldComputeBackend(Protocol):
    """Contract implemented by optional streamed field accelerators."""

    identifier: str
    label: str

    def supports(self, mode: str, values: dict[str, Any], family: str) -> bool:
        """Return whether this backend implements the exact request."""
        ...

    def warmup(self) -> Result[str]:
        """Initialize and validate the optional compute runtime."""
        ...

    def evaluate_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
    ) -> Result[np.ndarray]:
        """Evaluate the scalar field and return host memory."""
        ...

    def evaluate_signed_field(
        self,
        grid: ModelGrid,
        values: dict[str, Any],
        threshold: float | np.ndarray,
        gap_threshold: float | None,
    ) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Evaluate field and signed morphology arrays."""
        ...
