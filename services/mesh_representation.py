"""Shared generated-mesh representation contract."""

from __future__ import annotations

MESH_REPRESENTATION_KEY = "mesh_representation"
SURFACE_MESH = "surface"
TETRAHEDRAL_VOLUME = "tetrahedral"
MESH_REPRESENTATIONS = (SURFACE_MESH, TETRAHEDRAL_VOLUME)
DEFAULT_MESH_REPRESENTATION = SURFACE_MESH


def normalized_mesh_representation(values: dict) -> str:
    """Return a supported generated-mesh representation."""
    value = str(values.get(MESH_REPRESENTATION_KEY, DEFAULT_MESH_REPRESENTATION))
    return value if value in MESH_REPRESENTATIONS else DEFAULT_MESH_REPRESENTATION


def tetrahedral_volume_requested(values: dict) -> bool:
    """Return whether full generation must include tetrahedral cells."""
    return normalized_mesh_representation(values) == TETRAHEDRAL_VOLUME

