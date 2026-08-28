from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np

from services.existing_hybrid_source_constants import EXISTING_HYBRID_SOURCE_KEY
from services.model_cache_constants import (
    MODEL_CACHE_DEFAULT_BYTE_LIMIT,
    MODEL_CACHE_DEFAULT_LIMIT,
    MODEL_CACHE_ENCODING,
    MODEL_CACHE_IMPORTED_GEOMETRY_KEY,
    MODEL_CACHE_IMPORTED_GEOMETRY_PATH_KEY,
    MODEL_CACHE_MESH_OVERRIDE_KEY,
    MODEL_CACHE_MODE_KEY,
    MODEL_CACHE_NAME_KEY,
    MODEL_CACHE_PATH_KEY,
    MODEL_CACHE_POINT_BUDGET_KEY,
    MODEL_CACHE_VALUES_KEY,
)
from services.object_memory import retained_array_bytes


class ModelCache:
    """Stores generated models and builds deterministic cache keys."""

    def __init__(
        self,
        limit: int = MODEL_CACHE_DEFAULT_LIMIT,
        byte_limit: int = MODEL_CACHE_DEFAULT_BYTE_LIMIT,
    ):
        self.limit = limit
        self.byte_limit = byte_limit
        self._models: dict[str, object] = {}
        self._sizes: dict[str, int] = {}
        self._preview_sizes: dict[str, int] = {}

    def get(self, cache_key: str) -> object | None:
        """Return a cached model when the key exists."""
        return self._models.get(cache_key)

    def store(self, cache_key: str, model: object) -> None:
        """Store a model and discard the oldest entries beyond the limit."""
        self._preview_sizes.pop(cache_key, None)
        self._models[cache_key] = model
        self._sizes[cache_key] = retained_array_bytes(model)
        self._trim_to_limit()
        self._trim_to_byte_limit(preserve_newest=True)

    def store_preview(self, cache_key: str, model: object, byte_limit: int) -> None:
        """Store a compact Preview model within an independent byte budget."""
        size = retained_array_bytes(model)
        self._models[cache_key] = model
        self._sizes[cache_key] = size
        self._preview_sizes[cache_key] = size
        self._trim_preview_bytes(max(0, int(byte_limit)))
        self._trim_to_limit()

    def set_limit(self, limit: int) -> None:
        """Update the cache size limit and discard excess old entries."""
        self.limit = max(0, int(limit))
        self._trim_to_limit()

    def set_byte_limit(self, byte_limit: int) -> None:
        """Update the retained-array budget and discard old models."""
        self.byte_limit = max(0, int(byte_limit))
        self._trim_to_byte_limit(preserve_newest=True)

    def clear(self) -> None:
        """Remove every cached model."""
        self._models.clear()
        self._sizes.clear()
        self._preview_sizes.clear()

    def build_key(
        self,
        mode: str,
        values: dict[str, Any],
        mesh_pts_override: int | None,
        imported_geometry: object | None,
    ) -> str:
        """Build a stable cache key for a generation request."""
        text = json.dumps(
            self._payload(mode, values, mesh_pts_override, imported_geometry),
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha1(text.encode(MODEL_CACHE_ENCODING)).hexdigest()

    def _payload(
        self,
        mode: str,
        values: dict[str, Any],
        mesh_pts_override: int | None,
        imported_geometry: object | None,
    ) -> dict[str, Any]:
        return {
            MODEL_CACHE_MODE_KEY: mode,
            MODEL_CACHE_MESH_OVERRIDE_KEY: mesh_pts_override,
            MODEL_CACHE_POINT_BUDGET_KEY: values.get("_point_budget"),
            MODEL_CACHE_VALUES_KEY: self._cacheable_values(values),
            MODEL_CACHE_IMPORTED_GEOMETRY_PATH_KEY: self._geometry_path(imported_geometry),
        }

    def _cacheable_values(self, values: dict[str, Any]) -> dict[str, Any]:
        return {
            key: self._sanitize(value)
            for key, value in values.items()
            if key not in {MODEL_CACHE_IMPORTED_GEOMETRY_KEY, EXISTING_HYBRID_SOURCE_KEY}
        }

    def _sanitize(self, value: Any) -> Any:
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, dict):
            return self._sanitize_dict(value)
        if isinstance(value, list):
            return [self._sanitize(item) for item in value]
        if self._looks_like_named_path(value):
            return self._named_path_payload(value)
        return value

    def _sanitize_dict(self, value: dict[str, Any]) -> dict[str, Any]:
        return {
            key: self._sanitize(item)
            for key, item in value.items()
            if key not in {MODEL_CACHE_IMPORTED_GEOMETRY_KEY, EXISTING_HYBRID_SOURCE_KEY}
        }

    def _looks_like_named_path(self, value: Any) -> bool:
        return hasattr(value, MODEL_CACHE_PATH_KEY) and hasattr(value, MODEL_CACHE_NAME_KEY)

    def _named_path_payload(self, value: Any) -> dict[str, str]:
        return {
            MODEL_CACHE_PATH_KEY: str(getattr(value, MODEL_CACHE_PATH_KEY, "")),
            MODEL_CACHE_NAME_KEY: str(getattr(value, MODEL_CACHE_NAME_KEY, "")),
        }

    def _geometry_path(self, imported_geometry: object | None) -> str | None:
        if imported_geometry is None:
            return None
        path = getattr(imported_geometry, MODEL_CACHE_PATH_KEY, None)
        return str(path) if path is not None else None

    def _trim_to_limit(self) -> None:
        while len(self._models) > self.limit:
            oldest_key = next(iter(self._models))
            self._remove(oldest_key)

    def _trim_preview_bytes(self, byte_limit: int) -> None:
        while sum(self._preview_sizes.values()) > byte_limit and self._preview_sizes:
            self._remove(next(iter(self._preview_sizes)))

    def _trim_to_byte_limit(self, preserve_newest: bool) -> None:
        while sum(self._sizes.values()) > self.byte_limit:
            if preserve_newest and len(self._sizes) <= 1:
                return
            self._remove(next(iter(self._sizes)))

    def _remove(self, cache_key: str) -> None:
        self._models.pop(cache_key, None)
        self._sizes.pop(cache_key, None)
        self._preview_sizes.pop(cache_key, None)

