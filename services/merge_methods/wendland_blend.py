from __future__ import annotations

from typing import Mapping

import numpy as np

from .advanced_blend_constants import (
    ADVANCED_BLEND_WIDTH_DEFAULT,
    ADVANCED_BLEND_WIDTH_MAXIMUM,
    ADVANCED_BLEND_WIDTH_MINIMUM,
    ADVANCED_CENTER_SHIFT_DEFAULT,
    ADVANCED_CENTER_SHIFT_MAXIMUM,
    ADVANCED_CENTER_SHIFT_MINIMUM,
    NUMERICAL_EPSILON,
    WENDLAND_BLEND_DESCRIPTION,
    WENDLAND_BLEND_DISPLAY_NAME,
    WENDLAND_BLEND_EQUATION,
    WENDLAND_BLEND_KEY,
    WENDLAND_BLEND_NOTE,
)
from .base_merge_method import BaseMergeMethod, MergeContext, MergeFieldState, MergeMethodParameter, _as_float_array, transition_coordinate


class WendlandCompactBlendMethod(BaseMergeMethod):
    """Blend adjacent fields with a normalized Wendland C2 basis pair."""

    key = WENDLAND_BLEND_KEY
    display_name = WENDLAND_BLEND_DISPLAY_NAME
    short_description = WENDLAND_BLEND_DESCRIPTION
    equation_text = WENDLAND_BLEND_EQUATION
    academic_note = WENDLAND_BLEND_NOTE
    domain = "Compact-support RBF implicit-field interpolation."
    exactness = "Endpoint-preserving sampled-field transition approximation."
    limitations = ("Controls interpolation weights, not exact geometric topology.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        """Return controls for the compact-support transition."""
        return [
            MergeMethodParameter("blend_width", "Blend Width", ADVANCED_BLEND_WIDTH_DEFAULT, minimum=ADVANCED_BLEND_WIDTH_MINIMUM, maximum=ADVANCED_BLEND_WIDTH_MAXIMUM, unit="norm"),
            MergeMethodParameter("center_shift", "Transition Center Shift", ADVANCED_CENTER_SHIFT_DEFAULT, minimum=ADVANCED_CENTER_SHIFT_MINIMUM, maximum=ADVANCED_CENTER_SHIFT_MAXIMUM, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return fields interpolated by a Wendland C2 partition of unity."""
        coordinate = transition_coordinate(context, _width(params), _shift(params))
        weight = _wendland_weight(coordinate)
        threshold = _interpolate(left.threshold, right.threshold, left.raw_field, weight)
        raw_field = _interpolate(left.raw_field, right.raw_field, left.raw_field, weight)
        return MergeFieldState(right.name, right.family, raw_field, threshold, np.abs(raw_field) - threshold)


def _wendland_weight(coordinate: np.ndarray) -> np.ndarray:
    left_influence = _wendland_c2(coordinate)
    right_influence = _wendland_c2(1.0 - coordinate)
    return right_influence / np.maximum(left_influence + right_influence, NUMERICAL_EPSILON)


def _wendland_c2(radius: np.ndarray) -> np.ndarray:
    support = np.maximum(1.0 - np.clip(radius, 0.0, 1.0), 0.0)
    return np.power(support, 4) * ((4.0 * np.clip(radius, 0.0, 1.0)) + 1.0)


def _interpolate(left: np.ndarray, right: np.ndarray, template: np.ndarray, weight: np.ndarray) -> np.ndarray:
    left_values = _as_float_array(left, template)
    right_values = _as_float_array(right, template)
    return ((1.0 - weight) * left_values + weight * right_values).astype(np.float32, copy=False)


def _width(params: Mapping[str, float]) -> float:
    return float(params.get("blend_width", ADVANCED_BLEND_WIDTH_DEFAULT))


def _shift(params: Mapping[str, float]) -> float:
    return float(params.get("center_shift", ADVANCED_CENTER_SHIFT_DEFAULT))
