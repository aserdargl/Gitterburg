from __future__ import annotations

from threading import Lock
from typing import Any

from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    CPU_STREAMED_COMPUTE_BACKEND,
)
from services.field_backend_selection import FieldBackendSelection
from services.field_compute_backend import FieldComputeBackend


class FieldComputeBackendSelector:
    """Select one verified accelerator and preserve the CPU fallback."""

    def __init__(self, backends: tuple[FieldComputeBackend, ...]) -> None:
        self._backends = backends
        self._availability: dict[int, bool] = {}
        self._lock = Lock()

    def select(
        self,
        mode: str,
        values: dict[str, Any],
        family: str,
    ) -> FieldBackendSelection:
        """Select CUDA, OpenCL, or the canonical CPU implementation."""
        preference = _normalized_preference(values)
        if preference == COMPUTE_BACKEND_CPU:
            return _cpu_selection()
        for backend in self._eligible_backends(preference):
            if backend.supports(mode, values, family) and self._is_available(backend):
                return FieldBackendSelection(backend, backend.label)
        return _cpu_selection()

    def warmup(self) -> tuple[str, ...]:
        """Warm every optional backend without making startup fail."""
        labels = (
            backend.label for backend in self._backends
            if self._is_available(backend)
        )
        return tuple(dict.fromkeys(labels))

    def _eligible_backends(
        self,
        preference: str,
    ) -> tuple[FieldComputeBackend, ...]:
        if preference == COMPUTE_BACKEND_AUTO:
            return self._backends
        return tuple(
            backend for backend in self._backends
            if backend.identifier == preference
        )

    def _is_available(self, backend: FieldComputeBackend) -> bool:
        with self._lock:
            key = id(backend)
            if key not in self._availability:
                self._availability[key] = backend.warmup().is_success
            return self._availability[key]


def _normalized_preference(values: dict[str, Any]) -> str:
    value = str(
        values.get(COMPUTE_BACKEND_PREFERENCE_KEY, COMPUTE_BACKEND_AUTO)
    ).strip().lower()
    return value or COMPUTE_BACKEND_AUTO


def _cpu_selection() -> FieldBackendSelection:
    return FieldBackendSelection(None, CPU_STREAMED_COMPUTE_BACKEND)
