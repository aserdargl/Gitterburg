"""Texture Studio geometry history entities."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TextureGeometryState:
    """A restorable Texture Studio mesh and its selected faces."""

    mesh: Any
    selected_face_indices: frozenset[int]


@dataclass(frozen=True)
class TextureHistoryReference:
    """Paths and size of one serialized Texture Studio state."""

    mesh_path: Path
    selection_path: Path
    byte_count: int

