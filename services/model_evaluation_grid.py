from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import ModelGrid


TwistApplier = Callable[
    [np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[float], str, dict],
    tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray],
]


@dataclass(frozen=True)
class EvaluationGrid:
    """Coordinates used for scalar field evaluation."""

    object_real_x: np.ndarray
    object_real_y: np.ndarray
    object_real_z: np.ndarray
    eval_x_grid: np.ndarray
    eval_y_grid: np.ndarray
    eval_z_grid: np.ndarray
    eval_real_x: np.ndarray
    eval_real_y: np.ndarray
    eval_real_z: np.ndarray


def build_evaluation_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    model_grid: ModelGrid,
    twist_applier: TwistApplier,
) -> EvaluationGrid:
    """Build object-space and evaluation-space coordinates."""
    object_real_x = model_grid.real_x - context.object_offset[0]
    object_real_y = model_grid.real_y - context.object_offset[1]
    object_real_z = model_grid.real_z - context.object_offset[2]
    if values.get("twist_enabled"):
        return _twisted_grid(values, context, model_grid, object_real_x, object_real_y, object_real_z, twist_applier)
    return EvaluationGrid(object_real_x, object_real_y, object_real_z, model_grid.x_grid, model_grid.y_grid, model_grid.z_grid, object_real_x, object_real_y, object_real_z)


def _twisted_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    model_grid: ModelGrid,
    object_real_x: np.ndarray,
    object_real_y: np.ndarray,
    object_real_z: np.ndarray,
    twist_applier: TwistApplier,
) -> EvaluationGrid:
    eval_values = twist_applier(
        model_grid.x_grid,
        model_grid.y_grid,
        model_grid.z_grid,
        model_grid.real_x,
        model_grid.real_y,
        model_grid.real_z,
        context.lengths,
        values.get("twist_system", "cartesian"),
        values.get("twist_components", {}),
    )
    return EvaluationGrid(object_real_x, object_real_y, object_real_z, *eval_values)

