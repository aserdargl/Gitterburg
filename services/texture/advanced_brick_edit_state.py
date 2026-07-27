"""Editable source state retained for one applied advanced brick pattern."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Any

import numpy as np

from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern


@dataclass(frozen=True)
class AdvancedBrickEditState:
    """Store the source geometry and parameters needed to revise applied bricks."""

    source_mesh: Any
    selected_ids: frozenset[int]
    pattern: AdvancedBrickPattern
    alignment: AdvancedBrickAlignment
    color: str
    applied_signature: str

    @classmethod
    def create(cls, source_mesh, selected_ids: set[int], pattern, alignment, color: str, applied_mesh):
        """Create an independent editable record for one applied brick operation."""
        return cls(source_mesh.copy(deep=True), frozenset(selected_ids), pattern, alignment, color, _mesh_signature(applied_mesh))

    def matches_applied_mesh(self, mesh) -> bool:
        """Return whether no later geometry operation replaced the applied bricks."""
        return self.applied_signature == _mesh_signature(mesh)


def _mesh_signature(mesh) -> str:
    digest = sha256()
    for array in (mesh.points, mesh.faces):
        digest.update(np.ascontiguousarray(array).tobytes())
    return digest.hexdigest()
