"""Build the immediate viewport mesh for imported geometry files."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

IMPORT_PREVIEW_PRESERVE_COLORS_KEY = "preserve_colors"


@dataclass(frozen=True)
class ImportedRegionPreview:
    """Display mesh and region metadata for an immediate import preview."""

    mesh: Any
    vertices: np.ndarray
    faces: np.ndarray
    overlay_info: dict[str, Any]


def load_import_preview_mesh(paths: Sequence[str]):
    """Load and combine imported files into one display-ready surface mesh."""
    from services.import_geometry import load_imported_geometry

    meshes = [load_imported_geometry(path).mesh for path in paths]
    if not meshes:
        raise ValueError("No imported geometry is available for preview.")
    if len(meshes) == 1:
        return meshes[0]
    return _combine_meshes(meshes)


def load_region_import_preview(recipes: Sequence[Any]) -> ImportedRegionPreview:
    """Build a colored immediate preview from ordered R1, R2 region recipes."""
    meshes = [_load_recipe_surface(recipe) for recipe in recipes]
    if not meshes:
        raise ValueError("No imported regions are available for preview.")
    mesh = _combine_meshes(meshes)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:]
    overlay = {
        "mode": "regions",
        "regions": _region_ranges(recipes, meshes),
        IMPORT_PREVIEW_PRESERVE_COLORS_KEY: True,
    }
    return ImportedRegionPreview(mesh, np.asarray(mesh.points), faces, overlay)


def _combine_meshes(meshes):
    """Combine imported meshes without changing their source geometry."""
    combined = meshes[0].copy(deep=True)
    for mesh in meshes[1:]:
        combined = combined.merge(mesh, merge_points=False)
    return combined


def _load_recipe_surface(recipe):
    """Load one recipe surface and honor its configured unit scale."""
    from services.import_geometry import load_imported_geometry

    surface = load_imported_geometry(str(recipe.input)).mesh
    scale = float(getattr(recipe, "input_unit_scale", 1.0) or 1.0)
    if abs(scale - 1.0) <= np.finfo(float).eps:
        return surface
    scaled = surface.copy(deep=True)
    scaled.points = np.asarray(scaled.points) * scale
    return scaled


def _region_ranges(recipes: Sequence[Any], meshes: Sequence[Any]) -> list[dict[str, Any]]:
    """Return ordered face ranges carrying each recipe's display state."""
    ranges, start = [], 0
    for recipe, mesh in zip(recipes, meshes, strict=True):
        end = start + int(mesh.n_cells)
        ranges.append(_region_range(recipe, start, end))
        start = end
    return ranges


def _region_range(recipe, start: int, end: int) -> dict[str, Any]:
    """Map one imported recipe to the canonical renderer overlay contract."""
    return {
        "name": str(recipe.name),
        "color": getattr(recipe, "color", None),
        "transparent": bool(getattr(recipe, "transparent", False)),
        "hidden": bool(getattr(recipe, "hidden", False)),
        "invisibility": int(getattr(recipe, "invisibility", 0) or 0),
        "start": start,
        "end": end,
    }
