"""Input entity for an axis-aligned Region Studio attachment."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RegionAttachmentRequest:
    """Values selected by the user for a new adjacent region."""

    direction: str
    placement: str
    lengths: tuple[float, float, float]
    distance: float = 0.0

