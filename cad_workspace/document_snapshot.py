"""Immutable undo snapshot for the CAD document."""

from __future__ import annotations

from dataclasses import dataclass

from .feature_definition import CadFeatureDefinition
from .models import DocumentMode, FeatureRecord, SketchProfile


@dataclass(frozen=True)
class CadDocumentSnapshot:
    """Capture document state without copying immutable kernel shapes."""

    mode: DocumentMode
    profile: SketchProfile | None
    solid_shape: object | None
    selected_identifier: str | None
    features: tuple[FeatureRecord, ...]
    definitions: tuple[CadFeatureDefinition, ...]

