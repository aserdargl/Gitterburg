from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _as_float_array,
    gaussian_mask,
    smoothstep,
    transition_coordinate,
)


class GaussianLocalMergeMethod(BaseMergeMethod):
    key = "gaussian_local"
    display_name = "Gaussian Local Transition"
    short_description = "Localized transition concentrated around a Gaussian center."
    equation_text = "w(x) = smoothstep(t) * strength * exp(-||x-c||^2 / 2σ^2), used to localize the transition band."
    academic_note = "Creates a merge region concentrated around a user-controlled center instead of spreading the transition uniformly over the full cross-section."
    domain = "Localized implicit-field interpolation."
    exactness = "Gaussian-weighted sampled-field approximation."
    limitations = ("Areas outside the Gaussian support can remain mostly unmerged.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("blend_width", "Blend Width", 0.18, minimum=0.001, maximum=2.0, unit="norm"),
            MergeMethodParameter("center_x", "Center X", 0.5, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("center_y", "Center Y", 0.5, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("center_z", "Center Z", 0.5, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("sigma", "Sigma", 0.18, minimum=0.001, maximum=3.0, unit="norm"),
            MergeMethodParameter("strength", "Strength", 1.0, minimum=0.0, maximum=3.0),
            MergeMethodParameter("anisotropy_x", "Anisotropy X", 1.0, minimum=0.05, maximum=10.0),
            MergeMethodParameter("anisotropy_y", "Anisotropy Y", 1.0, minimum=0.05, maximum=10.0),
            MergeMethodParameter("anisotropy_z", "Anisotropy Z", 1.0, minimum=0.05, maximum=10.0),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        base_weight = smoothstep(transition_coordinate(context, float(params.get("blend_width", 0.18)), 0.0))
        local_mask = gaussian_mask(
            context,
            float(params.get("center_x", 0.5)),
            float(params.get("center_y", 0.5)),
            float(params.get("center_z", 0.5)),
            float(params.get("sigma", 0.18)),
            float(params.get("anisotropy_x", 1.0)),
            float(params.get("anisotropy_y", 1.0)),
            float(params.get("anisotropy_z", 1.0)),
        )
        weight = np.clip(base_weight * local_mask * float(params.get("strength", 1.0)), 0.0, 1.0)
        threshold = (1.0 - weight) * _as_float_array(left.threshold, left.raw_field) + weight * _as_float_array(right.threshold, right.raw_field)
        raw_field = (1.0 - weight) * left.raw_field + weight * right.raw_field
        signed = (1.0 - local_mask) * left.as_signed() + local_mask * (np.abs(raw_field) - threshold)
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw_field.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=signed.astype(np.float32, copy=False),
        )
