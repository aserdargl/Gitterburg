from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from services.generation_request import GenerationRequest
from services.generation_request_constants import (
    GENERATION_BOUNDARY_VALUE_KEY,
    GENERATION_DIRECT_GEOMETRY_VALUE_KEY,
    GENERATION_GEOMETRY_NAME_ATTRIBUTE,
    GENERATION_IMPORTED_GEOMETRY_VALUE_KEY,
    GENERATION_POINT_BUDGET_VALUE_KEY,
    GENERATION_PREVIEW_VALUE_KEY,
)
from services.preview_generation_policy import with_memory_optimized_preview
from services.model_service_constants import RETAIN_MESH_CHUNKS_KEY, STREAMED_GENERATION_REQUESTED_KEY
from services.streamed_generation_settings import streamed_generation_enabled

CacheKeyBuilder = Callable[[str, dict[str, Any], int | None, object | None], str]


@dataclass(frozen=True)
class GenerationRequestBuildInput:
    """Input required to build a generation request."""

    generation_id: int
    mode: str
    values: dict[str, Any]
    preview: bool
    mesh_override: int | None
    point_budget: int | None
    performance_profile: str
    imported_geometry: object | None
    direct_geometry: bool = False


class GenerationRequestBuilder:
    """Builds typed generation requests from collected UI values."""

    def __init__(self, build_cache_key: CacheKeyBuilder) -> None:
        self._build_cache_key = build_cache_key

    def build(self, input_data: GenerationRequestBuildInput) -> GenerationRequest:
        """Build a generation request with normalized values and cache key."""
        values = self._request_values(input_data)
        return GenerationRequest(
            generation_id=input_data.generation_id,
            mode=input_data.mode,
            values=values,
            preview=input_data.preview,
            mesh_override=input_data.mesh_override,
            point_budget=input_data.point_budget,
            performance_profile=input_data.performance_profile,
            cache_key=self._cache_key(input_data, values),
            direct_geometry=input_data.direct_geometry,
        )

    def _request_values(self, input_data: GenerationRequestBuildInput) -> dict[str, Any]:
        values = dict(input_data.values)
        values[STREAMED_GENERATION_REQUESTED_KEY] = streamed_generation_enabled()
        values[RETAIN_MESH_CHUNKS_KEY] = True
        values[GENERATION_PREVIEW_VALUE_KEY] = input_data.preview
        values[GENERATION_DIRECT_GEOMETRY_VALUE_KEY] = input_data.direct_geometry
        if self._should_attach_imported_geometry(values, input_data.imported_geometry):
            values[GENERATION_IMPORTED_GEOMETRY_VALUE_KEY] = input_data.imported_geometry
        values[GENERATION_POINT_BUDGET_VALUE_KEY] = input_data.point_budget
        return with_memory_optimized_preview(values) if input_data.preview else values

    def _should_attach_imported_geometry(self, values: dict[str, Any], imported_geometry: object | None) -> bool:
        if imported_geometry is None:
            return False
        return values.get(GENERATION_BOUNDARY_VALUE_KEY) == getattr(
            imported_geometry,
            GENERATION_GEOMETRY_NAME_ATTRIBUTE,
            None,
        )

    def _cache_key(self, input_data: GenerationRequestBuildInput, values: dict[str, Any]) -> str:
        return self._build_cache_key(
            input_data.mode,
            values,
            input_data.mesh_override,
            input_data.imported_geometry,
        )

