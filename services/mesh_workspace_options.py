from __future__ import annotations

from dataclasses import dataclass


MESH_WORKSPACE_OPTION_SOLID_TET = "solid_tet"
MESH_WORKSPACE_OPTION_FAST_HEX = "fast_hex"


@dataclass(frozen=True)
class MeshWorkspaceOption:
    """Selectable mesh operation shown in the Mesh workspace."""

    label: str
    value: str


MESH_WORKSPACE_MESH_OPTIONS = (
    MeshWorkspaceOption("Tetra", MESH_WORKSPACE_OPTION_SOLID_TET),
    MeshWorkspaceOption("Hexa", MESH_WORKSPACE_OPTION_FAST_HEX),
)
