from __future__ import annotations

from typing import Any

from services.model_service import GenerationCancelledError, generate_model
from services.result import Result


def generate_model_result(
    mode: str,
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    cancel_check: Any,
    is_preview: bool,
) -> Result[object]:
    """Generate a model and expose the result through the Result pattern."""
    try:
        model = generate_model(mode, values, mesh_pts_override, point_budget, cancel_check, is_preview)
        return Result.ok(model)
    except GenerationCancelledError as exc:
        return Result.fail(str(exc))
    except Exception as exc:
        return Result.fail(f"Model generation failed: {exc}")
