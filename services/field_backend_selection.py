from __future__ import annotations

from dataclasses import dataclass

from services.field_compute_backend import FieldComputeBackend


@dataclass(frozen=True)
class FieldBackendSelection:
    """Selected accelerator, or CPU when backend is None."""

    backend: FieldComputeBackend | None
    label: str

    @property
    def is_accelerated(self) -> bool:
        """Return whether an optional accelerator was selected."""
        return self.backend is not None

