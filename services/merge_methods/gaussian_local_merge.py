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
)
from .gaussian_local_constants import (
    GAUSSIAN_DEFAULT_ANISOTROPY,
    GAUSSIAN_DEFAULT_BLEND_WIDTH,
    GAUSSIAN_DEFAULT_CENTER,
    GAUSSIAN_DEFAULT_SIGMA,
    GAUSSIAN_DEFAULT_STRENGTH,
    GAUSSIAN_LOCAL_DESCRIPTION,
    GAUSSIAN_LOCAL_EQUATION,
    GAUSSIAN_LOCAL_NOTE,
    GAUSSIAN_MIN_TRANSITION_CELLS,
    GAUSSIAN_SPACING_EPSILON,
)


class GaussianLocalMergeMethod(BaseMergeMethod):
    key = "gaussian_local"
    display_name = "Gaussian Local Transition"
    short_description = GAUSSIAN_LOCAL_DESCRIPTION
    equation_text = GAUSSIAN_LOCAL_EQUATION
    academic_note = GAUSSIAN_LOCAL_NOTE
    domain = "Localized implicit-field interpolation."
    exactness = "Gaussian-weighted sampled-field approximation."
    limitations = ("Areas outside the Gaussian support can remain mostly unmerged.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        """Return the editable parameters for the localized merge."""
        return [
            MergeMethodParameter("blend_width", "Blend Width", GAUSSIAN_DEFAULT_BLEND_WIDTH, minimum=0.001, maximum=2.0, unit="norm"),
            MergeMethodParameter("center_x", "Center X", GAUSSIAN_DEFAULT_CENTER, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("center_y", "Center Y", GAUSSIAN_DEFAULT_CENTER, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("center_z", "Center Z", GAUSSIAN_DEFAULT_CENTER, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("sigma", "Sigma", GAUSSIAN_DEFAULT_SIGMA, minimum=0.001, maximum=3.0, unit="norm"),
            MergeMethodParameter("strength", "Strength", GAUSSIAN_DEFAULT_STRENGTH, minimum=0.0, maximum=3.0),
            MergeMethodParameter("anisotropy_x", "Anisotropy X", GAUSSIAN_DEFAULT_ANISOTROPY, minimum=0.05, maximum=10.0),
            MergeMethodParameter("anisotropy_y", "Anisotropy Y", GAUSSIAN_DEFAULT_ANISOTROPY, minimum=0.05, maximum=10.0),
            MergeMethodParameter("anisotropy_z", "Anisotropy Z", GAUSSIAN_DEFAULT_ANISOTROPY, minimum=0.05, maximum=10.0),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Blend both structures locally without changing their signed morphology."""
        weight = _localized_transition_weight(context, params)
        return _merged_state(left, right, weight)


def _localized_transition_weight(context: MergeContext, params: Mapping[str, float]) -> np.ndarray:
    target_width = _value(params, "blend_width", GAUSSIAN_DEFAULT_BLEND_WIDTH)
    influence = np.clip(_gaussian_influence(context, params) * _value(params, "strength", GAUSSIAN_DEFAULT_STRENGTH), 0.0, 1.0)
    resolved_width = _resolved_transition_width(context.coord, target_width)
    resolved_weight = _transition_weight(context, resolved_width)
    target_weight = _transition_weight(context, target_width)
    return resolved_weight + influence * (target_weight - resolved_weight)


def _resolved_transition_width(coordinate: np.ndarray, target_width: float) -> float:
    spacing = _coordinate_spacing(coordinate)
    return max(min(target_width, spacing * GAUSSIAN_MIN_TRANSITION_CELLS), GAUSSIAN_SPACING_EPSILON)


def _transition_weight(context: MergeContext, width: float) -> np.ndarray:
    start = context.boundary_position - (width * 0.5)
    return smoothstep((context.coord - start) / width)


def _coordinate_spacing(coordinate: np.ndarray) -> float:
    differences = [np.abs(np.diff(coordinate, axis=axis)) for axis in range(coordinate.ndim) if coordinate.shape[axis] > 1]
    positive = [values[values > GAUSSIAN_SPACING_EPSILON] for values in differences]
    minimums = [float(np.min(values)) for values in positive if values.size]
    return min(minimums, default=GAUSSIAN_SPACING_EPSILON)


def _gaussian_influence(context: MergeContext, params: Mapping[str, float]) -> np.ndarray:
    return gaussian_mask(
        context,
        _value(params, "center_x", GAUSSIAN_DEFAULT_CENTER),
        _value(params, "center_y", GAUSSIAN_DEFAULT_CENTER),
        _value(params, "center_z", GAUSSIAN_DEFAULT_CENTER),
        _value(params, "sigma", GAUSSIAN_DEFAULT_SIGMA),
        _value(params, "anisotropy_x", GAUSSIAN_DEFAULT_ANISOTROPY),
        _value(params, "anisotropy_y", GAUSSIAN_DEFAULT_ANISOTROPY),
        _value(params, "anisotropy_z", GAUSSIAN_DEFAULT_ANISOTROPY),
    )


def _merged_state(left: MergeFieldState, right: MergeFieldState, weight: np.ndarray) -> MergeFieldState:
    left_threshold = _as_float_array(left.threshold, left.raw_field)
    right_threshold = _as_float_array(right.threshold, right.raw_field)
    return MergeFieldState(
        name=right.name, family=right.family,
        raw_field=_interpolate(left.raw_field, right.raw_field, weight).astype(np.float32, copy=False),
        threshold=_interpolate(left_threshold, right_threshold, weight).astype(np.float32, copy=False),
        signed_field=_interpolate(left.as_signed(), right.as_signed(), weight).astype(np.float32, copy=False),
        signed_field_authoritative=True,
    )


def _interpolate(left: np.ndarray, right: np.ndarray, weight: np.ndarray) -> np.ndarray:
    return (1.0 - weight) * left + weight * right


def _value(params: Mapping[str, float], key: str, default: float) -> float:
    return float(params.get(key, default))
