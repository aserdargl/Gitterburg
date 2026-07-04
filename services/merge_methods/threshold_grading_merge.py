from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _as_float_array,
    smoothstep,
    transition_coordinate,
)


class ThresholdGradingMergeMethod(BaseMergeMethod):
    key = "threshold_grading"
    display_name = "Thickness Grading / Threshold Grading"
    short_description = "Gradually grades wall threshold across the merge region."
    equation_text = "T(x) = (1-w)Tstart + wTend, while the implicit field is blended across the same transition corridor."
    academic_note = "Useful when the structural continuity is acceptable but the user wants controlled wall-thickness evolution between adjacent architectures."
    domain = "Implicit-field interpolation with threshold grading."
    exactness = "Scalar threshold transition approximation."
    limitations = ("Controls wall threshold evolution but does not solve physical material continuity.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("start_scale", "Start Threshold Scale", 1.0, minimum=0.05, maximum=10.0),
            MergeMethodParameter("end_scale", "End Threshold Scale", 1.0, minimum=0.05, maximum=10.0),
            MergeMethodParameter("grading_width", "Grading Width", 0.2, minimum=0.001, maximum=2.0, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        weight = smoothstep(transition_coordinate(context, float(params.get("grading_width", 0.2)), 0.0))
        left_threshold = _as_float_array(left.threshold, left.raw_field) * float(params.get("start_scale", 1.0))
        right_threshold = _as_float_array(right.threshold, right.raw_field) * float(params.get("end_scale", 1.0))
        threshold = (1.0 - weight) * left_threshold + weight * right_threshold
        raw_field = (1.0 - weight) * left.raw_field + weight * right.raw_field
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw_field.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=np.abs(raw_field) - threshold,
        )
