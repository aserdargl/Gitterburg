from __future__ import annotations

from typing import Any

import numpy as np

from services.compute_backend_constants import COMPUTE_BACKEND_PREFERENCE_KEY
from services.fusion_field_compute_constants import (
    FUSION_POROUS_MODES,
    NO_FUSION_POROUS_ACCELERATOR_ERROR,
)
from services.fusion_field_compute_result import FusionFieldComputeResult
from services.porous_field_compute_service import PorousFieldComputeService
from services.porous_field_request import PorousFieldRequest
from services.result import Result


class FusionPorousComputeService:
    """Evaluate supported porous Fusion components through shared GPU policy."""

    def __init__(self, compute_service: PorousFieldComputeService) -> None:
        self._compute_service = compute_service

    def evaluate(
        self,
        structure: dict[str, Any],
        real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
        lengths: tuple[float, float, float],
        shape: tuple[int, ...],
        preference: str,
    ) -> Result[FusionFieldComputeResult]:
        """Evaluate one standard porous Fusion component."""
        name = str(structure.get("tpms", structure.get("name", "")))
        if name not in FUSION_POROUS_MODES:
            return Result.fail(NO_FUSION_POROUS_ACCELERATOR_ERROR)
        request = _request(
            name, structure, real_coordinates, lengths, shape, preference,
        )
        result = self._compute_service.evaluate(request)
        return Result.ok(FusionFieldComputeResult(result.field, result.backend))


def _request(
    name, structure, coordinates, lengths, shape, preference,
) -> PorousFieldRequest:
    scale = max(float(structure.get("scale", 1.0)), 1e-6)
    values = dict(structure)
    values[COMPUTE_BACKEND_PREFERENCE_KEY] = preference
    values["foam_sigma"] = float(values.get("foam_sigma", 1.6)) / scale
    scaled_coordinates = tuple(axis * scale for axis in coordinates)
    scaled_lengths = tuple(float(length) * scale for length in lengths)
    return PorousFieldRequest(
        name, values, shape, scaled_coordinates, scaled_lengths,
    )
