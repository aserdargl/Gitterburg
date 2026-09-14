"""Serializable parameter definition for one exact CAD feature."""

from __future__ import annotations

from dataclasses import dataclass

from .models import SketchProfile


@dataclass(frozen=True)
class CadFeatureDefinition:
    """Store enough data to deterministically rebuild one feature."""

    identifier: str
    feature_type: str
    parameters: dict[str, float]
    profile: SketchProfile | None = None
    result_mode: str = ""

