from __future__ import annotations

from typing import Any, Protocol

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
    ) -> Result[object]:
        """Generate a model and return a result envelope."""
        ...

    def current_stage(self) -> str:
        """Return the current generation stage name."""
        ...
