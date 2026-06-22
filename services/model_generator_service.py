from __future__ import annotations

from typing import Any, Callable

from services.model_generation_result import generate_model_result
from services.model_service import current_generation_stage
from services.result import Result


class ModelGeneratorService:
    """Adapts model_service functions to an injectable generator service."""

    def __init__(
        self,
        generate_handler: Callable[[str, dict[str, Any], int | None, int | None, Any, bool], Result[object]] = generate_model_result,
        stage_handler: Callable[[], str] = current_generation_stage,
    ):
        self._generate_handler = generate_handler
        self._stage_handler = stage_handler

    def generate(
        self,
        mode: str,
        values: dict[str, Any],
        mesh_pts_override: int | None,
        point_budget: int | None,
        cancel_check: Any,
        is_preview: bool,
    ) -> Result[object]:
        """Generate a model through the core model service."""
        return self._generate_handler(mode, values, mesh_pts_override, point_budget, cancel_check, is_preview)

    def current_stage(self) -> str:
        """Return the current model generation stage."""
        return self._stage_handler()
