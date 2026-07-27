from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from services.mesh_chunk_progress import MeshChunkProgress
from services.model_entities import GeneratedModel


ModelGenerator = Callable[..., GeneratedModel]


@dataclass(frozen=True)
class ModelGenerationCommand:
    """Inputs required by a specialized model-generation strategy."""

    mode: str
    values: dict[str, Any]
    generator: ModelGenerator
    mesh_pts_override: int | None
    point_budget: int | None
    cancel_check: Any | None
    is_preview: bool
    mesh_chunk_reporter: Callable[[MeshChunkProgress], None] | None


GenerationMatcher = Callable[[ModelGenerationCommand], bool]
GenerationHandler = Callable[[ModelGenerationCommand], GeneratedModel]


@dataclass(frozen=True)
class ModelGenerationRoute:
    """Match a generation command to one specialized handler."""

    matches: GenerationMatcher
    generate: GenerationHandler


@dataclass(frozen=True)
class ModelGenerationResolution:
    """Represent the result of optional specialized routing."""

    matched: bool
    model: GeneratedModel | None = None


class ModelGenerationRegistry:
    """Resolve specialized generation without changing the orchestrator."""

    def __init__(self, routes: tuple[ModelGenerationRoute, ...]) -> None:
        self._routes = routes

    def resolve(
        self,
        command: ModelGenerationCommand,
    ) -> ModelGenerationResolution:
        """Execute the first specialized route matching the command."""
        route = next(
            (item for item in self._routes if item.matches(command)),
            None,
        )
        if route is None:
            return ModelGenerationResolution(False)
        return ModelGenerationResolution(True, route.generate(command))

    def with_route(
        self,
        route: ModelGenerationRoute,
    ) -> "ModelGenerationRegistry":
        """Return an extended registry without modifying current routes."""
        return ModelGenerationRegistry((*self._routes, route))

