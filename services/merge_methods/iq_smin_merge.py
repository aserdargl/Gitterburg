from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    transition_coordinate,
)


def _smooth_min(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    k = max(float(k), 1e-6)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return np.where(
        (h <= 0.0) | (h >= 1.0),
        np.minimum(a, b),
        a * h + b * (1.0 - h) - k * h * (1.0 - h),
    )


class IQSmoothMinMergeMethod(BaseMergeMethod):
    key = "iq_smin"
    display_name = "Polynomial Smooth Boolean / IQ Smooth Min"
    short_description = "Soft Boolean-style fusion between two implicit fields."
    equation_text = "smin(a,b,k) = mix(b,a,h) - k*h*(1-h), with h = clamp(0.5 + 0.5*(b-a)/k, 0, 1)."
    academic_note = "Creates a smooth Boolean union-like interface and reduces hard seams compared with a sharp minimum operator."
    domain = "Signed implicit-field smooth union."
    exactness = "Smooth Boolean-style sampled-field approximation."
    limitations = ("Union-like result is not an exact CAD solid boolean operation.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("smoothing_k", "Smoothing Factor k", 0.12, minimum=0.0001, maximum=5.0),
            MergeMethodParameter("blend_width", "Local Blend Width", 0.18, minimum=0.001, maximum=2.0, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        width = float(params.get("blend_width", 0.18))
        t = transition_coordinate(context, width, 0.0)
        left_signed = left.as_signed()
        right_signed = right.as_signed()
        fused = _smooth_min(left_signed, right_signed, float(params.get("smoothing_k", 0.12)))
        signed = np.where(
            t <= 0.0,
            left_signed,
            np.where(t >= 1.0, right_signed, fused),
        ).astype(np.float32, copy=False)
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=signed,
            threshold=np.zeros_like(signed, dtype=np.float32),
            signed_field=signed,
        )
