from __future__ import annotations

from typing import Any, Protocol


class ModelCacheProtocol(Protocol):
    """Contract required by model-generation UI consumers."""

    def get(self, cache_key: str) -> object | None:
        """Return a cached model when available."""
        ...

    def store(self, cache_key: str, model: object) -> None:
        """Store a generated model."""
        ...

    def store_preview(
        self,
        cache_key: str,
        model: object,
        byte_limit: int,
    ) -> None:
        """Store a preview model within its byte budget."""
        ...

    def clear(self) -> None:
        """Remove all cached models."""
        ...

    def build_key(
        self,
        mode: str,
        values: dict[str, Any],
        mesh_pts_override: int | None,
        imported_geometry: object | None,
    ) -> str:
        """Build a deterministic generation cache key."""
        ...

