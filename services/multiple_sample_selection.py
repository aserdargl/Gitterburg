from __future__ import annotations

from typing import Any

from services.multiple_design_constants import (
    MULTIPLE_OVERLAY_MODE,
    MULTIPLE_OVERLAY_MODE_KEY,
    MULTIPLE_OVERLAY_REGIONS_KEY,
    MULTIPLE_REGION_END_KEY,
    MULTIPLE_REGION_START_KEY,
)


def multiple_sample_index_for_face(overlay: dict[str, Any] | None, face_id: int) -> int | None:
    """Return the Multiple sample index owning a combined-mesh face id."""
    if not _is_multiple_region_overlay(overlay) or int(face_id) < 0:
        return None
    for index, region in enumerate(overlay.get(MULTIPLE_OVERLAY_REGIONS_KEY, [])):
        if _region_contains_face(region, int(face_id)):
            return index
    return None


def _is_multiple_region_overlay(overlay: dict[str, Any] | None) -> bool:
    return isinstance(overlay, dict) and overlay.get(MULTIPLE_OVERLAY_MODE_KEY) == MULTIPLE_OVERLAY_MODE


def _region_contains_face(region: dict[str, Any], face_id: int) -> bool:
    start = int(region.get(MULTIPLE_REGION_START_KEY, 0))
    end = int(region.get(MULTIPLE_REGION_END_KEY, start))
    return start <= face_id < end
