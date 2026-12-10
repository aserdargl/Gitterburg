from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _RUST_MERGE,
    interpolated_threshold,
    transition_weights,
)
from .iq_smin_constants import (
    IQ_BLEND_ENVELOPE_SCALE,
    IQ_DEFAULT_BLEND_WIDTH,
    IQ_DEFAULT_SMOOTHING,
    IQ_MIN_SMOOTHING,
    IQ_SMIN_DESCRIPTION,
    IQ_SMIN_EQUATION,
    IQ_SMIN_NOTE,
)


def _smooth_min(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    k = max(float(k), IQ_MIN_SMOOTHING)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return np.where(
        (h <= 0.0) | (h >= 1.0),
        np.minimum(a, b),
        a * h + b * (1.0 - h) - k * h * (1.0 - h),
    )


def _localized_smooth_union(
    left: np.ndarray,
    right: np.ndarray,
    weight: np.ndarray,
    smoothing: float,
) -> np.ndarray:
    smoothing = max(float(smoothing), IQ_MIN_SMOOTHING)
    merged = _RUST_MERGE.blend_merge_fields(
        "iq_smin", left, right, weight, smoothing, IQ_BLEND_ENVELOPE_SCALE,
    )
    if merged is not None:
        return merged
    base = (1.0 - weight) * left + weight * right
    contrast = np.clip(np.abs(left - right) / smoothing, 0.0, 1.0)
    envelope = IQ_BLEND_ENVELOPE_SCALE * weight * (1.0 - weight) * contrast
    union = _smooth_min(left, right, smoothing)
    return ((1.0 - envelope) * base + envelope * union).astype(np.float32, copy=False)


def _iq_merge_state(
    left: MergeFieldState,
    right: MergeFieldState,
    signed: np.ndarray,
    weight: np.ndarray,
) -> MergeFieldState:
    return MergeFieldState(
        name=right.name,
        family=right.family,
        raw_field=signed,
        threshold=interpolated_threshold(left, right, weight),
        signed_field=signed,
        signed_field_authoritative=True,
    )


class IQSmoothMinMergeMethod(BaseMergeMethod):
    key = "iq_smin"
    display_name = "Polynomial Smooth Boolean / IQ Smooth Min"
    short_description = IQ_SMIN_DESCRIPTION
    equation_text = IQ_SMIN_EQUATION
    academic_note = IQ_SMIN_NOTE
    domain = "Signed implicit-field smooth union."
    exactness = "Smooth Boolean-style sampled-field approximation."
    limitations = ("Union-like result is not an exact CAD solid boolean operation.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        """Return the editable parameters for the local IQ smooth union."""
        return [
            MergeMethodParameter("smoothing_k", "Smoothing Factor k", IQ_DEFAULT_SMOOTHING, minimum=0.0001, maximum=5.0),
            MergeMethodParameter("blend_width", "Local Blend Width", IQ_DEFAULT_BLEND_WIDTH, minimum=0.001, maximum=2.0, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return a contact-local, endpoint-preserving smooth union."""
        width = float(params.get("blend_width", IQ_DEFAULT_BLEND_WIDTH))
        weight = transition_weights(context, width, profile="smoothstep")
        left_signed = left.as_signed()
        right_signed = right.as_signed()
        smoothing = float(params.get("smoothing_k", IQ_DEFAULT_SMOOTHING))
        signed = _localized_smooth_union(left_signed, right_signed, weight, smoothing)
        return _iq_merge_state(left, right, signed, weight)
