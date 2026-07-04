from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _as_float_array,
    smootherstep,
    transition_coordinate,
)


class SmoothstepMergeMethod(BaseMergeMethod):
    key = "smoothstep"
    display_name = "Hermite Interpolation / Smoothstep"
    short_description = "Smooth polynomial transition between adjacent structures."
    equation_text = "F(x) = (1-w)F1 + wF2, where w = smootherstep(t) gives a C1/C2-continuous transition."
    academic_note = "Uses a Hermite-style polynomial weight to reduce abrupt geometric discontinuities in neighboring implicit fields."
    domain = "Algebraic implicit-field interpolation."
    exactness = "Smooth sampled-field interpolation approximation."
    limitations = ("Smooths the scalar transition but does not prove manifold or topology preservation.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("blend_width", "Blend Width", 0.18, minimum=0.001, maximum=2.0, unit="norm"),
            MergeMethodParameter("center_shift", "Transition Center Shift", 0.0, minimum=-1.0, maximum=1.0, unit="norm"),
            MergeMethodParameter("profile_power", "Smoothness Profile", 1.0, minimum=0.1, maximum=8.0),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        t = transition_coordinate(
            context,
            float(params.get("blend_width", 0.18)),
            float(params.get("center_shift", 0.0)),
        )
        power = max(float(params.get("profile_power", 1.0)), 1e-3)
        weight = smootherstep(np.power(t, 1.0 / power))
        threshold = (1.0 - weight) * _as_float_array(left.threshold, left.raw_field) + weight * _as_float_array(right.threshold, right.raw_field)
        raw_field = (1.0 - weight) * left.raw_field + weight * right.raw_field
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw_field.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=np.abs(raw_field) - threshold,
        )
