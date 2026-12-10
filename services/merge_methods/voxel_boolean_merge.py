from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    _RUST_MERGE,
    _as_float_array,
    _interpolate,
    _transition_profile,
    interpolated_threshold,
)


class UnionMergeMethod(BaseMergeMethod):
    key = "union"
    display_name = "Voxel Boolean Union"
    short_description = "Boolean-style union in signed-field space."
    equation_text = "S(x) = min(S1, S2)"
    academic_note = "Approximates a voxel-domain union by combining signed fields with the implicit minimum operator."
    domain = "Signed-field boolean approximation."
    exactness = "Sampled implicit-field approximation, not exact CAD boolean."
    limitations = ("Resolution-dependent and does not operate on B-rep or mesh topology.",)

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        return _boolean_state(left, right, "union")


class IntersectionMergeMethod(BaseMergeMethod):
    key = "intersection"
    display_name = "Voxel Boolean Intersection"
    short_description = "Boolean-style intersection in signed-field space."
    equation_text = "S(x) = max(S1, S2)"
    academic_note = "Approximates a voxel-domain intersection by combining signed fields with the implicit maximum operator."
    domain = "Signed-field boolean approximation."
    exactness = "Sampled implicit-field approximation, not exact CAD boolean."
    limitations = ("Resolution-dependent and does not operate on B-rep or mesh topology.",)

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        return _boolean_state(left, right, "intersection")


class DifferenceMergeMethod(BaseMergeMethod):
    key = "difference"
    display_name = "Voxel Boolean Difference"
    short_description = "Subtracts the right field from the left field in signed-field space."
    equation_text = "S(x) = max(S1, -S2)"
    academic_note = "Approximates a voxel-domain subtraction by carving the second signed field out of the first."
    domain = "Signed-field boolean approximation."
    exactness = "Sampled implicit-field approximation, not exact CAD boolean."
    limitations = ("Resolution-dependent and does not operate on B-rep or mesh topology.",)

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        return _boolean_state(left, right, "difference")


class MaskingSpatialPartitionMergeMethod(BaseMergeMethod):
    key = "masking_partition"
    display_name = "Masking / Spatial Partitioning"
    short_description = "Partitions space with a controllable mask and assigns one structure to each side."
    equation_text = "S(x) = (1-w)S1 + wS2, where w is driven by a spatial partition mask."
    academic_note = "Useful for direct left-right or region-wise assignment where the transition is governed by a spatial partition rather than field interpolation alone."
    domain = "Spatial partition of sampled signed fields."
    exactness = "Mask-driven sampled-field assignment approximation."
    limitations = ("Does not compute physical overlap removal between exact solids.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("partition_center", "Partition Center", 0.5, minimum=-0.5, maximum=1.5, unit="norm"),
            MergeMethodParameter("transition_width", "Transition Width", 0.08, minimum=0.0, maximum=2.0, unit="norm"),
            MergeMethodParameter("invert_mask", "Invert Mask", "No", kind="choice", options=("No", "Yes")),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float | str],
    ) -> MergeFieldState:
        center = float(params.get("partition_center", 0.5)) + float(getattr(context, "penetration_shift", 0.0))
        width = max(float(params.get("transition_width", 0.08)), 1e-5)
        start = center - 0.5 * width
        weight = _transition_profile(context.coord, start, width, "smoothstep")
        if str(params.get("invert_mask", "No")) == "Yes":
            weight = 1.0 - weight
        signed = _interpolate(left.as_signed(), right.as_signed(), weight)
        threshold = interpolated_threshold(left, right, weight)
        return MergeFieldState(name=right.name, family=right.family, raw_field=signed, threshold=threshold, signed_field=signed, signed_field_authoritative=True)


def _boolean_state(
    left: MergeFieldState,
    right: MergeFieldState,
    method: str,
) -> MergeFieldState:
    left_signed = left.as_signed()
    right_signed = right.as_signed()
    left_threshold = _as_float_array(left.threshold, left.raw_field)
    right_threshold = _as_float_array(right.threshold, right.raw_field)
    merged = _RUST_MERGE.merge_voxel_fields(method, left_signed, right_signed, left_threshold, right_threshold)
    if merged is not None:
        signed, threshold = merged
    else:
        if method == "union":
            use_right = right_signed < left_signed
            signed = np.minimum(left_signed, right_signed)
        else:
            if method == "difference":
                right_signed = -right_signed
            use_right = right_signed > left_signed
            signed = np.maximum(left_signed, right_signed)
        signed = signed.astype(np.float32, copy=False)
        threshold = np.where(use_right, right_threshold, left_threshold).astype(np.float32, copy=False)
    return MergeFieldState(
        right.name, right.family, signed, threshold,
        signed, signed_field_authoritative=True,
    )
