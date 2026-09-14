"""Domain value objects for the CAD prototype."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class DocumentMode(str, Enum):
    """Represent the active CAD document editing mode."""

    IDLE = "idle"
    SKETCH_EDIT = "sketch_edit"
    SKETCH_READY = "sketch_ready"
    SOLID = "solid"


class ProfileKind(str, Enum):
    """Identify a supported planar sketch profile."""

    RECTANGLE = "rectangle"
    CIRCLE = "circle"


@dataclass(frozen=True)
class SketchProfile:
    """Describe one planar sketch profile on the XY plane."""

    kind: ProfileKind
    first: tuple[float, float]
    second: tuple[float, float]


@dataclass(frozen=True)
class FeatureRecord:
    """Describe one item displayed in the feature tree."""

    identifier: str
    name: str
    feature_type: str


@dataclass(frozen=True)
class CommandContext:
    """Provide the central state used to enable CAD commands."""

    mode: DocumentMode
    plane_selected: bool
    has_profile: bool
    has_solid: bool
    sketch_selected: bool
    can_undo: bool = False
    can_redo: bool = False


@dataclass(frozen=True)
class PreparedCadMesh:
    """Contain render-ready indexed mesh arrays and backend provenance."""

    vertices: object
    faces: object
    backend: str
