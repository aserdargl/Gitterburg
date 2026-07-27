from __future__ import annotations

from threading import Lock
from typing import Any

from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.porous_field_backend import PorousFieldBackend


class PorousFieldBackendSelector:
    """Select an available porous-field accelerator."""

    def __init__(self, backends: tuple[PorousFieldBackend, ...]) -> None:
        self._backends = backends
        self._availability: dict[int, bool] = {}
        self._lock = Lock()

    def select(
        self,
        mode: str,
        values: dict[str, Any],
    ) -> PorousFieldBackend | None:
        """Return an available requested backend or the CPU fallback."""
        preference = _preference(values)
        if preference == COMPUTE_BACKEND_CPU:
            return None
        for backend in self._eligible(preference):
            if backend.supports(mode) and self._is_available(backend):
                return backend
        return None

    def _eligible(self, preference: str):
        if preference == COMPUTE_BACKEND_AUTO:
            return self._backends
        return tuple(
            backend for backend in self._backends
            if backend.identifier == preference
        )

    def _is_available(self, backend: PorousFieldBackend) -> bool:
        with self._lock:
            key = id(backend)
            if key not in self._availability:
                self._availability[key] = backend.warmup().is_success
            return self._availability[key]


def _preference(values: dict[str, Any]) -> str:
    value = str(
        values.get(COMPUTE_BACKEND_PREFERENCE_KEY, COMPUTE_BACKEND_AUTO)
    ).strip().lower()
    return value or COMPUTE_BACKEND_AUTO

