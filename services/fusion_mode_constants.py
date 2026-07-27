from __future__ import annotations

FUSION_STANDARD_MODE = "Fusion"
FUSION_NESTED_MODE = "Nested"
FUSION_ARRANGEMENT_KEY = "fusion_arrangement"
FUSION_ARRANGEMENT_STACKED = "stacked"
FUSION_ARRANGEMENT_NESTED = "nested"
FUSION_MODE_NAMES = {FUSION_STANDARD_MODE, FUSION_NESTED_MODE}
FUSION_NESTED_DEFAULT_MERGE_DISPLAY = "Masking / Spatial Partitioning"
FUSION_NESTED_INNER_SIZE_MM = 10.0
FUSION_NESTED_LAYER_SIZE_MM = 5.0
FUSION_NESTED_MASKING_METHOD_KEY = "masking_partition"
FUSION_NESTED_PARTITION_CENTER_KEY = "partition_center"
FUSION_NESTED_PARTITION_CENTER_DEFAULT = 1.0
FUSION_NESTED_MERGE_AXIS = "XY"
FUSION_WORKSPACE_MODES = (FUSION_STANDARD_MODE, FUSION_NESTED_MODE)


def nested_volume_default_size(index: int) -> float:
    """Return the incremental size default for one Nested volume layer."""
    return FUSION_NESTED_INNER_SIZE_MM if int(index) <= 0 else FUSION_NESTED_LAYER_SIZE_MM


def is_fusion_mode(mode: str) -> bool:
    """Return whether the mode belongs to the Fusion workspace."""
    from mode_catalog import FUSION_METHOD_DEFAULTS

    return mode in FUSION_MODE_NAMES or mode in FUSION_METHOD_DEFAULTS
