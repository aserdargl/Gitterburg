from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from services.generation_display_timing import GenerationDisplayTiming


@dataclass(frozen=True)
class GenerationRequest:
    """Carries all data needed to generate a model."""

    generation_id: int
    mode: str
    values: dict[str, Any]
    preview: bool
    mesh_override: int | None
    point_budget: int | None
    performance_profile: str
    cache_key: str
    direct_geometry: bool = False
    display_timing: GenerationDisplayTiming = field(
        default_factory=GenerationDisplayTiming, compare=False, repr=False,
    )
    naming_snapshot: dict = field(default_factory=dict, compare=False, repr=False)
