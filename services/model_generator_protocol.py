from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from services.generation_progress import GenerationProgress
from services.mesh_chunk_progress import MeshChunkProgress
from services.result import Result


class ModelGeneratorProtocol(Protocol):
    """Generates model objects from generation requests."""

    def generate(
        self,
        mode: str,
        values: dict[str, Any],
        mesh_pts_override: int | None,
        point_budget: int | None,
        cancel_check: Any,
        is_preview: bool,
        mesh_chunk_reporter: Callable[[MeshChunkProgress], None] | None = None,
    ) -> Result[object]:
        """Generate a model and return a result envelope."""
        ...

    def current_stage(self) -> str:
        """Return the current generation stage name."""
        ...

    def current_progress(self) -> GenerationProgress:
        """Return the current generation stage and percentage."""
        ...
