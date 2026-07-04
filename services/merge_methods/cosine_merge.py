from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import BaseMergeMethod, MergeContext, MergeFieldState, MergeMethodParameter, _as_float_array, transition_coordinate
from .cosine_merge_constants import (
    COSINE_BLEND_WIDTH_DEFAULT,
    COSINE_BLEND_WIDTH_MAXIMUM,
    COSINE_BLEND_WIDTH_MINIMUM,
    COSINE_CENTER_SHIFT_DEFAULT,
    COSINE_CENTER_SHIFT_MAXIMUM,
    COSINE_CENTER_SHIFT_MINIMUM,
    COSINE_MERGE_ACADEMIC_NOTE,
    COSINE_MERGE_DESCRIPTION,
    COSINE_MERGE_DISPLAY_NAME,
    COSINE_MERGE_EQUATION,
    COSINE_MERGE_KEY,
)


class CosineMergeMethod(BaseMergeMethod):
    """Merge adjacent fields with a monotonic raised-cosine weight."""

    key = COSINE_MERGE_KEY
    display_name = COSINE_MERGE_DISPLAY_NAME
    short_description = COSINE_MERGE_DESCRIPTION
    equation_text = COSINE_MERGE_EQUATION
    academic_note = COSINE_MERGE_ACADEMIC_NOTE
    domain = "Algebraic implicit-field interpolation."
    exactness = "Smooth sampled-field interpolation approximation."
    limitations = ("Provides endpoint-smooth weighting, not exact geometric blending.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        """Return controls used by the raised-cosine transition."""
        return [
            MergeMethodParameter("blend_width", "Blend Width", COSINE_BLEND_WIDTH_DEFAULT, minimum=COSINE_BLEND_WIDTH_MINIMUM, maximum=COSINE_BLEND_WIDTH_MAXIMUM, unit="norm"),
            MergeMethodParameter("center_shift", "Transition Center Shift", COSINE_CENTER_SHIFT_DEFAULT, minimum=COSINE_CENTER_SHIFT_MINIMUM, maximum=COSINE_CENTER_SHIFT_MAXIMUM, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return fields interpolated with a monotonic raised-cosine weight."""
        width = float(params.get("blend_width", COSINE_BLEND_WIDTH_DEFAULT))
        shift = float(params.get("center_shift", COSINE_CENTER_SHIFT_DEFAULT))
        coordinate = transition_coordinate(context, width, shift)
        weight = 0.5 * (1.0 - np.cos(np.pi * coordinate))
        threshold = self._interpolate(left.threshold, right.threshold, left.raw_field, weight)
        raw_field = self._interpolate(left.raw_field, right.raw_field, left.raw_field, weight)
        return MergeFieldState(right.name, right.family, raw_field, threshold, np.abs(raw_field) - threshold)

    @staticmethod
    def _interpolate(left: np.ndarray, right: np.ndarray, template: np.ndarray, weight: np.ndarray) -> np.ndarray:
        left_values = _as_float_array(left, template)
        right_values = _as_float_array(right, template)
        return ((1.0 - weight) * left_values + weight * right_values).astype(np.float32, copy=False)
