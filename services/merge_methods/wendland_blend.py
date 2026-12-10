from __future__ import annotations

from typing import Mapping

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
from .base_merge_method import BaseMergeMethod, MergeContext, MergeFieldState, MergeMethodParameter, interpolated_merge_state, transition_weights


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
        weight = transition_weights(
            context, _width(params), _shift(params),
            profile="wendland", parameters=(NUMERICAL_EPSILON, 0.0, 0.0),
        )
        return interpolated_merge_state(left, right, weight)


def _width(params: Mapping[str, float]) -> float:
    return float(params.get("blend_width", ADVANCED_BLEND_WIDTH_DEFAULT))


def _shift(params: Mapping[str, float]) -> float:
    return float(params.get("center_shift", ADVANCED_CENTER_SHIFT_DEFAULT))
