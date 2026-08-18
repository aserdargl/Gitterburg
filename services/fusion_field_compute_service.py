from __future__ import annotations

from typing import Any

import numpy as np

from constants import DEFAULT_TPMS_ITEM
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    FUSION_CUDA_COMPUTE_BACKEND,
    FUSION_OPENCL_COMPUTE_BACKEND,
)
from services.field_compute_backend_selector import FieldComputeBackendSelector
from services.fusion_field_compute_constants import (
    FUSION_ACCELERATION_ERROR,
    FUSION_COMPONENT_COMPUTE_MODE,
    NO_FUSION_ACCELERATOR_ERROR,
)
from services.fusion_field_compute_result import FusionFieldComputeResult
from services.fusion_field_grid import build_fusion_field_grid
from services.result import Result
from services.tpms_compute_constants import TPMS_STRUCTURE_KEY


class FusionFieldComputeService:
    """Evaluate supported Fusion component fields through the shared selector."""

    def __init__(self, selector: FieldComputeBackendSelector) -> None:
        self._selector = selector

    def evaluate(
        self,
        structure: dict[str, Any],
        phase_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
        real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
        mask: np.ndarray,
        preference: str,
    ) -> Result[FusionFieldComputeResult]:
        """Evaluate one exact built-in Fusion component on an accelerator."""
        values = _backend_values(structure, preference)
        family = str(structure.get("family", "tpms"))
        selection = self._selector.select(
            FUSION_COMPONENT_COMPUTE_MODE, values, family,
        )
        if selection.backend is None:
            return Result.fail(NO_FUSION_ACCELERATOR_ERROR)
        grid = build_fusion_field_grid(phase_coordinates, real_coordinates, mask)
        evaluated = selection.backend.evaluate_field(grid, values)
        if not evaluated.is_success or evaluated.value is None:
            return Result.fail(evaluated.error or FUSION_ACCELERATION_ERROR)
        label = (
            FUSION_CUDA_COMPUTE_BACKEND
            if selection.backend.identifier == COMPUTE_BACKEND_CUDA
            else FUSION_OPENCL_COMPUTE_BACKEND
        )
        return Result.ok(FusionFieldComputeResult(evaluated.value, label))


def _backend_values(
    structure: dict[str, Any],
    preference: str,
) -> dict[str, Any]:
    values = dict(structure)
    values[TPMS_STRUCTURE_KEY] = str(
        structure.get(TPMS_STRUCTURE_KEY, structure.get("name", DEFAULT_TPMS_ITEM))
    )
    values[COMPUTE_BACKEND_PREFERENCE_KEY] = preference
    return values
