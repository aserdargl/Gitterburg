from __future__ import annotations


_SHORT_MERGE_METHOD_LABELS = {
    "Linear Interpolation (Lerp)": "Linear",
    "Hermite Interpolation / Smoothstep": "Sigmoid",
    "Raised Cosine Transition": "Cosine",
    "Gaussian Local Transition": "Radial",
    "Periodic Oscillatory Blend": "Periodic",
    "Periodic / Sinusoidal Transition": "Periodic",
    "Polynomial Smooth Boolean / IQ Smooth Min": "IQ Min",
    "Thickness Grading / Threshold Grading": "Threshold",
    "Threshold Grading": "Threshold",
    "R-Function Based Merge": "R Func",
    "Voxel Boolean Union": "Union",
    "Boolean Union": "Union",
    "Voxel Boolean Intersection": "Intersection",
    "Boolean Intersection": "Intersection",
    "Voxel Boolean Difference": "Difference",
    "Boolean Difference": "Difference",
    "Masking / Spatial Partitioning": "Masking",
    "Masking / Spatial Partition": "Masking",
    "Gradient-Normalized Distance Blend": "Distance",
    "Wendland C2 Compact Blend": "Wendland",
}


def short_merge_method_label(display_name: str) -> str:
    """Return the shared compact label for a merge method display name."""
    return _SHORT_MERGE_METHOD_LABELS.get(display_name, display_name)
