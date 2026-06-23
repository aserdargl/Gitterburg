from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np

from services.model_cache_constants import (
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


class ModelCache:
    """Stores generated models and builds deterministic cache keys."""

    def __init__(self, limit: int = MODEL_CACHE_DEFAULT_LIMIT):
        self.limit = limit
        self._models: dict[str, object] = {}

    def get(self, cache_key: str) -> object | None:
        """Return a cached model when the key exists."""
        return self._models.get(cache_key)

    def store(self, cache_key: str, model: object) -> None:
        """Store a model and discard the oldest entries beyond the limit."""
        self._models[cache_key] = model
        self._trim_to_limit()

    def set_limit(self, limit: int) -> None:
        """Update the cache size limit and discard excess old entries."""
        self.limit = max(0, int(limit))
        self._trim_to_limit()

    def clear(self) -> None:
        """Remove every cached model."""
        self._models.clear()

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
            if key != MODEL_CACHE_IMPORTED_GEOMETRY_KEY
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
            if key != MODEL_CACHE_IMPORTED_GEOMETRY_KEY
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
            self._models.pop(oldest_key, None)

