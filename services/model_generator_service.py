from __future__ import annotations

from typing import Any, Callable

from services.generation_progress import (
    DEFAULT_GENERATION_PROGRESS,
    GenerationProgress,
    GenerationProgressReader,
)
from services.mesh_chunk_progress import MeshChunkProgress
from services.result import Result

GenerateHandler = Callable[..., Result[object]]


def _generate_model_result(*args, **kwargs) -> Result[object]:
    """Load calculation dependencies on the generation worker's first request."""
    from services.model_generation_result import generate_model_result

    return generate_model_result(*args, **kwargs)


class ModelGeneratorService:
    """Adapts model_service functions to an injectable generator service."""

    def __init__(
        self,
        generate_handler: GenerateHandler = _generate_model_result,
        progress_reader: GenerationProgressReader = DEFAULT_GENERATION_PROGRESS,
    ):
        self._generate_handler = generate_handler
        self._progress_reader = progress_reader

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
        """Generate a model through the core model service."""
        return self._generate_handler(
            mode, values, mesh_pts_override, point_budget, cancel_check,
            is_preview, mesh_chunk_reporter,
        )

    def current_stage(self) -> str:
        """Return the current model generation stage."""
        return self._progress_reader.current_stage()

    def current_progress(self) -> GenerationProgress:
        """Return the current model generation stage and percentage."""
        return self._progress_reader.current_progress()
