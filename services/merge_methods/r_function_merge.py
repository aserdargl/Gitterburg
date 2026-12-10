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
    transition_coordinate,
)
from .r_function_constants import (
    R_FUNCTION_BLEND_WIDTH_DEFAULT,
    R_FUNCTION_BLEND_WIDTH_MAXIMUM,
    R_FUNCTION_BLEND_WIDTH_MINIMUM,
    R_FUNCTION_EMPHASIS_DEFAULT,
    R_FUNCTION_EMPHASIS_MAXIMUM,
    R_FUNCTION_EMPHASIS_MINIMUM,
    R_FUNCTION_EQUATION,
    R_FUNCTION_SHARPNESS_DEFAULT,
    R_FUNCTION_SHARPNESS_MAXIMUM,
    R_FUNCTION_SHARPNESS_MINIMUM,
)


def _r_union(a: np.ndarray, b: np.ndarray, sharpness: float, emphasis: float) -> np.ndarray:
    smooth = a + b - _stable_lp_radius(a, b, sharpness)
    return _emphasized_boolean(np.minimum(a, b), smooth, emphasis)


def _r_intersection(a: np.ndarray, b: np.ndarray, sharpness: float, emphasis: float) -> np.ndarray:
    smooth = a + b + _stable_lp_radius(a, b, sharpness)
    return _emphasized_boolean(np.maximum(a, b), smooth, emphasis)


def _stable_lp_radius(a: np.ndarray, b: np.ndarray, sharpness: float) -> np.ndarray:
    power = max(float(sharpness), R_FUNCTION_SHARPNESS_MINIMUM)
    scale = np.maximum(np.abs(a), np.abs(b))
    safe_scale = np.maximum(scale, np.finfo(np.float32).tiny)
    normalized = np.power(np.abs(a) / safe_scale, power) + np.power(np.abs(b) / safe_scale, power)
    return np.where(scale > 0.0, safe_scale * np.power(normalized, 1.0 / power), 0.0)


def _emphasized_boolean(exact: np.ndarray, smooth: np.ndarray, emphasis: float) -> np.ndarray:
    weight = np.clip(float(emphasis), R_FUNCTION_EMPHASIS_MINIMUM, R_FUNCTION_EMPHASIS_MAXIMUM)
    return exact + weight * (smooth - exact)


class RFunctionMergeMethod(BaseMergeMethod):
    key = "r_function"
    display_name = "R-Function Based Merge"
    short_description = "Sharp or mathematically controlled implicit combination."
    equation_text = R_FUNCTION_EQUATION
    academic_note = "R-functions offer a mathematically controlled implicit composition framework and can preserve sharper interfaces than polynomial field interpolation."
    domain = "Implicit R-function composition."
    exactness = "Analytical implicit-field operator evaluated on a sampled grid."
    limitations = ("Current UI exposes Union and Intersection only; it is not a CAD solid boolean.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("operator_type", "Operator Type", "Union", kind="choice", options=("Union", "Intersection")),
            MergeMethodParameter("sharpness", "Sharpness", R_FUNCTION_SHARPNESS_DEFAULT, minimum=R_FUNCTION_SHARPNESS_MINIMUM, maximum=R_FUNCTION_SHARPNESS_MAXIMUM),
            MergeMethodParameter("boundary_emphasis", "Boundary Emphasis", R_FUNCTION_EMPHASIS_DEFAULT, minimum=R_FUNCTION_EMPHASIS_MINIMUM, maximum=R_FUNCTION_EMPHASIS_MAXIMUM),
            MergeMethodParameter("blend_width", "Local Blend Width", R_FUNCTION_BLEND_WIDTH_DEFAULT, minimum=R_FUNCTION_BLEND_WIDTH_MINIMUM, maximum=R_FUNCTION_BLEND_WIDTH_MAXIMUM, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float | str],
    ) -> MergeFieldState:
        """Return a sign-preserving local R-function composition."""
        t = transition_coordinate(context, float(params.get("blend_width", R_FUNCTION_BLEND_WIDTH_DEFAULT)), 0.0)
        left_signed = left.as_signed()
        right_signed = right.as_signed()
        signed = _localized_r_function(left_signed, right_signed, t, params)
        return _signed_state(left, right, signed, t)


def _localized_r_function(
    left: np.ndarray, right: np.ndarray, weight: np.ndarray, params: Mapping[str, float | str],
) -> np.ndarray:
    sharpness = float(params.get("sharpness", R_FUNCTION_SHARPNESS_DEFAULT))
    emphasis = float(params.get("boundary_emphasis", R_FUNCTION_EMPHASIS_DEFAULT))
    intersection = str(params.get("operator_type", "Union")) == "Intersection"
    power = max(sharpness, R_FUNCTION_SHARPNESS_MINIMUM)
    clamped_emphasis = float(np.clip(emphasis, R_FUNCTION_EMPHASIS_MINIMUM, R_FUNCTION_EMPHASIS_MAXIMUM))
    merged = _RUST_MERGE.blend_merge_fields(
        "r_function", left, right, weight, power, clamped_emphasis, intersection=intersection,
    )
    if merged is not None:
        return merged
    operation = _r_intersection if intersection else _r_union
    fused = operation(left, right, sharpness, emphasis)
    signed = np.where(weight <= 0.0, left, np.where(weight >= 1.0, right, fused))
    return signed.astype(np.float32, copy=False)


def _signed_state(
    left: MergeFieldState,
    right: MergeFieldState,
    signed: np.ndarray,
    weight: np.ndarray,
) -> MergeFieldState:
    return MergeFieldState(
        right.name, right.family, signed, interpolated_threshold(left, right, weight),
        signed, signed_field_authoritative=True,
    )
