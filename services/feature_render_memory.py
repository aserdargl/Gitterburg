from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.model_cache_constants import MODEL_CACHE_DEFAULT_BYTE_LIMIT
from services.object_memory import retained_array_bytes


@dataclass(frozen=True)
class FeatureRenderSnapshot:
    """Retain the last generated render state for one feature route."""

    model: Any
    mesh: Any
    mesh_parts: tuple[Any, ...]
    solid_mesh: Any
    is_visual_preview: bool
    is_direct_geometry: bool
    product_cache_key: str | None


class FeatureRenderMemory:
    """Keep feature render snapshots in process memory."""

    def __init__(self, byte_limit: int = MODEL_CACHE_DEFAULT_BYTE_LIMIT) -> None:
        self.byte_limit = max(0, int(byte_limit))
        self._snapshots: dict[str, FeatureRenderSnapshot] = {}
        self._sizes: dict[str, int] = {}

    def remember(self, route_key: str, snapshot: FeatureRenderSnapshot) -> None:
        """Remember the latest render state for a feature route."""
        self.remove(route_key)
        self._snapshots[route_key] = snapshot
        self._sizes[route_key] = retained_array_bytes(snapshot)
        self._trim_to_byte_limit()

    def recall(self, route_key: str) -> FeatureRenderSnapshot | None:
        """Return the latest render state for a feature route."""
        return self._snapshots.get(route_key)

    def remove(self, route_key: str) -> None:
        """Forget a removed feature route."""
        self._snapshots.pop(route_key, None)
        self._sizes.pop(route_key, None)

    def clear(self) -> None:
        """Forget every feature render snapshot."""
        self._snapshots.clear()
        self._sizes.clear()

    def _trim_to_byte_limit(self) -> None:
        while sum(self._sizes.values()) > self.byte_limit and len(self._sizes) > 1:
            self.remove(next(iter(self._sizes)))
