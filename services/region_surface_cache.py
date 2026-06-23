from __future__ import annotations

from typing import Any

from services.region_surface_cache_constants import REGION_SURFACE_CACHE_LIMIT

_SURFACE_CACHE: dict[tuple[int, int, int], Any] = {}


def cached_region_surface(mesh: Any) -> Any:
    """Return a normalized cached surface for a region mesh."""
    key = _surface_key(mesh)
    cached = _SURFACE_CACHE.get(key)
    if cached is not None:
        return cached
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    _SURFACE_CACHE[key] = surface
    _trim_surface_cache()
    return surface


def clear_region_surface_cache() -> None:
    """Clear cached normalized region surfaces."""
    _SURFACE_CACHE.clear()


def _surface_key(mesh: Any) -> tuple[int, int, int]:
    return (
        id(mesh),
        int(getattr(mesh, "n_points", 0) or 0),
        int(getattr(mesh, "n_cells", 0) or 0),
    )


def _trim_surface_cache() -> None:
    while len(_SURFACE_CACHE) > REGION_SURFACE_CACHE_LIMIT:
        oldest_key = next(iter(_SURFACE_CACHE))
        _SURFACE_CACHE.pop(oldest_key, None)

