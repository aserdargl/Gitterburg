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


def _r_union(a: np.ndarray, b: np.ndarray, sharpness: float, emphasis: float) -> np.ndarray:
    p = max(float(sharpness), 1.0)
    radial = np.power(np.abs(a) ** p + np.abs(b) ** p, 1.0 / p)
    return a + b - emphasis * radial


def _r_intersection(a: np.ndarray, b: np.ndarray, sharpness: float, emphasis: float) -> np.ndarray:
    p = max(float(sharpness), 1.0)
    radial = np.power(np.abs(a) ** p + np.abs(b) ** p, 1.0 / p)
    return a + b + emphasis * radial


class RFunctionMergeMethod(BaseMergeMethod):
    key = "r_function"
    display_name = "R-Function Based Merge"
    short_description = "Sharp or mathematically controlled implicit combination."
    equation_text = "R(a,b) = a + b ± λ (|a|^p + |b|^p)^(1/p), evaluated locally around the transition interface."
    academic_note = "R-functions offer a mathematically controlled implicit composition framework and can preserve sharper interfaces than polynomial field interpolation."
    domain = "Implicit R-function composition."
    exactness = "Analytical implicit-field operator evaluated on a sampled grid."
    limitations = ("Current UI exposes Union and Intersection only; it is not a CAD solid boolean.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("operator_type", "Operator Type", "Union", kind="choice", options=("Union", "Intersection")),
            MergeMethodParameter("sharpness", "Sharpness", 2.0, minimum=1.0, maximum=64.0),
            MergeMethodParameter("boundary_emphasis", "Boundary Emphasis", 1.0, minimum=0.0, maximum=6.0),
            MergeMethodParameter("blend_width", "Local Blend Width", 0.14, minimum=0.001, maximum=2.0, unit="norm"),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float | str],
    ) -> MergeFieldState:
        t = transition_coordinate(context, float(params.get("blend_width", 0.14)), 0.0)
        left_signed = left.as_signed()
        right_signed = right.as_signed()
        if str(params.get("operator_type", "Union")) == "Intersection":
            fused = _r_intersection(left_signed, right_signed, float(params.get("sharpness", 2.0)), float(params.get("boundary_emphasis", 1.0)))
        else:
            fused = _r_union(left_signed, right_signed, float(params.get("sharpness", 2.0)), float(params.get("boundary_emphasis", 1.0)))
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
