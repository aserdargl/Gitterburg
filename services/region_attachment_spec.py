"""Serializable provenance for a Region Studio attachment."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RegionAttachmentSpec:
    """Describe how a generated region is attached to its parent."""

    parent_region: str
    direction: str
    placement: str
    distance: float = 0.0


def region_attachment_spec_from_dict(raw: Any) -> RegionAttachmentSpec | None:
    """Restore attachment provenance from persisted project data."""
    if not isinstance(raw, dict) or not raw.get("parent_region"):
        return None
    return RegionAttachmentSpec(
        str(raw["parent_region"]), str(raw["direction"]),
        str(raw["placement"]), float(raw.get("distance", 0.0)),
    )

