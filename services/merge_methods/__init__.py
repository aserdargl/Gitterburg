from __future__ import annotations

from .base_merge_method import BaseMergeMethod, MergeContext, MergeFieldState, MergeMethodParameter
from .cosine_merge import CosineMergeMethod
from .distance_blend import GradientNormalizedDistanceBlendMethod
from .gaussian_local_merge import GaussianLocalMergeMethod
from .iq_smin_merge import IQSmoothMinMergeMethod
from .lerp_merge import LerpMergeMethod
from .no_merge_method import NoMergeMethod
from .no_merge_constants import NO_MERGE_KEY
from .periodic_merge import PeriodicMergeMethod
from .r_function_merge import RFunctionMergeMethod
from .smoothstep_merge import SmoothstepMergeMethod
from .threshold_grading_merge import ThresholdGradingMergeMethod
from .voxel_boolean_merge import (
    DifferenceMergeMethod,
    IntersectionMergeMethod,
    MaskingSpatialPartitionMergeMethod,
    UnionMergeMethod,
)
from .wendland_blend import WendlandCompactBlendMethod

MERGE_METHODS: dict[str, BaseMergeMethod] = {
    method.key: method
    for method in [
        LerpMergeMethod(),
        SmoothstepMergeMethod(),
        CosineMergeMethod(),
        IQSmoothMinMergeMethod(),
        ThresholdGradingMergeMethod(),
        GaussianLocalMergeMethod(),
        PeriodicMergeMethod(),
        RFunctionMergeMethod(),
        UnionMergeMethod(),
        IntersectionMergeMethod(),
        DifferenceMergeMethod(),
        MaskingSpatialPartitionMergeMethod(),
        NoMergeMethod(),
        GradientNormalizedDistanceBlendMethod(),
        WendlandCompactBlendMethod(),
    ]
}


def get_merge_method(method_key: str) -> BaseMergeMethod:
    """Return the merge method for a saved method key."""
    return MERGE_METHODS.get(method_key, MERGE_METHODS["smoothstep"])


def merge_method_options() -> list[str]:
    """Return display names with no-merge kept at the bottom."""
    return [method.display_name for method in _display_ordered_merge_methods()]


def merge_method_by_display_name(display_name: str) -> BaseMergeMethod:
    """Return the merge method matching a UI display name."""
    for method in MERGE_METHODS.values():
        if method.display_name == display_name:
            return method
    return MERGE_METHODS["smoothstep"]


def merge_method_key_from_display(display_name: str) -> str:
    """Return the saved method key matching a UI display name."""
    return merge_method_by_display_name(display_name).key


def _display_ordered_merge_methods() -> list[BaseMergeMethod]:
    methods = [method for key, method in MERGE_METHODS.items() if key != NO_MERGE_KEY]
    no_merge = MERGE_METHODS.get(NO_MERGE_KEY)
    if no_merge is not None:
        methods.append(no_merge)
    return methods
