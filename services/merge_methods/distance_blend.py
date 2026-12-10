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
    DISTANCE_BLEND_DESCRIPTION,
    DISTANCE_BLEND_DISPLAY_NAME,
    DISTANCE_BLEND_EQUATION,
    DISTANCE_BLEND_KEY,
    DISTANCE_BLEND_NOTE,
    GRADIENT_FLOOR_DEFAULT,
    GRADIENT_FLOOR_MAXIMUM,
    GRADIENT_FLOOR_MINIMUM,
)
from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _RUST_MERGE,
    interpolated_threshold,
    transition_weights,
)


class GradientNormalizedDistanceBlendMethod(BaseMergeMethod):
    """Blend first-order pseudo-distance approximations of signed fields."""

    key = DISTANCE_BLEND_KEY
    display_name = DISTANCE_BLEND_DISPLAY_NAME
    short_description = DISTANCE_BLEND_DESCRIPTION
    equation_text = DISTANCE_BLEND_EQUATION
    academic_note = DISTANCE_BLEND_NOTE
    domain = "Gradient-normalized implicit-field blending."
    exactness = "First-order pseudo-distance approximation."
    limitations = ("Not an exact signed-distance reinitialization or exact solid blend.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        """Return controls for the pseudo-distance transition."""
        return [
            MergeMethodParameter("blend_width", "Blend Width", ADVANCED_BLEND_WIDTH_DEFAULT, minimum=ADVANCED_BLEND_WIDTH_MINIMUM, maximum=ADVANCED_BLEND_WIDTH_MAXIMUM, unit="norm"),
            MergeMethodParameter("center_shift", "Transition Center Shift", ADVANCED_CENTER_SHIFT_DEFAULT, minimum=ADVANCED_CENTER_SHIFT_MINIMUM, maximum=ADVANCED_CENTER_SHIFT_MAXIMUM, unit="norm"),
            MergeMethodParameter("gradient_floor", "Gradient Floor", GRADIENT_FLOOR_DEFAULT, minimum=GRADIENT_FLOOR_MINIMUM, maximum=GRADIENT_FLOOR_MAXIMUM),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return a blend of gradient-normalized signed fields."""
        weight = transition_weights(
            context, _width(params), _shift(params), profile="smootherstep", parameters=(1.0, 0.0, 0.0),
        )
        floor = max(float(params.get("gradient_floor", GRADIENT_FLOOR_DEFAULT)), GRADIENT_FLOOR_MINIMUM)
        left_distance = _pseudo_distance(left.as_signed(), context.lengths, floor)
        right_distance = _pseudo_distance(right.as_signed(), context.lengths, floor)
        signed = _blend_distances(left_distance, right_distance, weight)
        threshold = interpolated_threshold(left, right, weight)
        return MergeFieldState(right.name, right.family, signed, threshold, signed, signed_field_authoritative=True)


def _blend_distances(left: np.ndarray, right: np.ndarray, weight: np.ndarray) -> np.ndarray:
    np.multiply(right, weight, out=right)
    np.subtract(1.0, weight, out=weight)
    np.multiply(left, weight, out=left)
    np.subtract(1.0, weight, out=weight)
    np.add(left, right, out=left)
    return left


def _pseudo_distance(field: np.ndarray, lengths: tuple[float, float, float], floor: float) -> np.ndarray:
    native = _RUST_MERGE.merge_pseudo_distance(field, lengths, floor)
    if native is not None:
        return native
    gradient_sq = np.zeros_like(field, dtype=np.float32)
    for axis in range(min(field.ndim, len(lengths))):
        if field.shape[axis] > 1:
            spacing = max(float(lengths[axis]) / float(field.shape[axis] - 1), floor)
            gradient = np.gradient(field, spacing, axis=axis)
            np.square(gradient, out=gradient)
            np.add(gradient_sq, gradient, out=gradient_sq)
    np.sqrt(gradient_sq, out=gradient_sq)
    np.maximum(gradient_sq, floor, out=gradient_sq)
    return np.divide(field, gradient_sq, dtype=np.float32)


def _width(params: Mapping[str, float]) -> float:
    return float(params.get("blend_width", ADVANCED_BLEND_WIDTH_DEFAULT))


def _shift(params: Mapping[str, float]) -> float:
    return float(params.get("center_shift", ADVANCED_CENTER_SHIFT_DEFAULT))
