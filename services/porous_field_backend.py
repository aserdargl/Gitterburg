from typing import Protocol

import numpy as np

from services.porous_field_request import PorousFieldRequest
from services.result import Result


class PorousFieldBackend(Protocol):
    """Contract for optional standard porous-field accelerators."""

    identifier: str
    label: str

    def supports(self, mode: str) -> bool:
        """Return whether this backend implements the porous mode."""
        ...

    def warmup(self) -> Result[str]:
        """Initialize the optional runtime."""
        ...

    def evaluate(self, request: PorousFieldRequest) -> Result[np.ndarray]:
        """Evaluate one porous scalar field."""
        ...

