from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _as_float_array,
    clamp01,
    smoothstep,
    transition_coordinate,
)


class PeriodicMergeMethod(BaseMergeMethod):
    key = "periodic"
    display_name = "Periodic Oscillatory Blend"
    short_description = "Periodic blending that alternates the two structures across the merge corridor."
    equation_text = "w(x) = envelope(x) * (0.5 + 0.5 sin(2π f x + φ)), used to create oscillatory transitions."
    academic_note = "Useful for banded or wavering fusion zones where the transition should rhythmically alternate between adjacent fields."
    domain = "Oscillatory implicit-field interpolation."
    exactness = "Periodic sampled-field transition approximation."
    limitations = ("Can introduce repeated transition bands; it is not a homogenization model.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("blend_width", "Blend Width", 0.22, minimum=0.001, maximum=2.0, unit="norm"),
            MergeMethodParameter("frequency", "Frequency", 3.0, minimum=0.1, maximum=50.0),
            MergeMethodParameter("phase", "Phase", 0.0, minimum=-720.0, maximum=720.0, unit="deg"),
            MergeMethodParameter("amplitude", "Amplitude", 1.0, minimum=0.0, maximum=3.0),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        t = transition_coordinate(context, float(params.get("blend_width", 0.22)), 0.0)
        envelope = smoothstep(t)
        phase_rad = np.radians(float(params.get("phase", 0.0)))
        oscillation = 0.5 + 0.5 * np.sin((2.0 * np.pi * float(params.get("frequency", 3.0)) * t) + phase_rad)
        weight = clamp01((1.0 - float(params.get("amplitude", 1.0))) * envelope + float(params.get("amplitude", 1.0)) * envelope * oscillation)
        threshold = (1.0 - weight) * _as_float_array(left.threshold, left.raw_field) + weight * _as_float_array(right.threshold, right.raw_field)
        raw_field = (1.0 - weight) * left.raw_field + weight * right.raw_field
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw_field.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=np.abs(raw_field) - threshold,
        )
