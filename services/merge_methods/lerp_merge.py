from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _as_float_array,
    transition_coordinate,
)


class LerpMergeMethod(BaseMergeMethod):
    key = "lerp"
    display_name = "Linear Interpolation (Lerp)"
    short_description = "Simple linear field blending between adjacent structures."
    equation_text = "F(x) = (1-w)F1 + wF2, with w varying linearly across the transition band."
    academic_note = "Provides a direct first-order transition between neighboring implicit fields with minimal computational overhead."
    domain = "Algebraic implicit-field interpolation."
    exactness = "Sampled-field interpolation approximation."
    limitations = ("Does not enforce signed-distance quality or topology guarantees.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("blend_width", "Blend Width", 0.16, minimum=0.001, maximum=2.0, unit="norm"),
            MergeMethodParameter("center_shift", "Center Shift", 0.0, minimum=-1.0, maximum=1.0, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        weight = transition_coordinate(
            context,
            float(params.get("blend_width", 0.16)),
            float(params.get("center_shift", 0.0)),
        )
        threshold = (1.0 - weight) * _as_float_array(left.threshold, left.raw_field) + weight * _as_float_array(right.threshold, right.raw_field)
        raw_field = (1.0 - weight) * left.raw_field + weight * right.raw_field
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw_field.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=np.abs(raw_field) - threshold,
        )
