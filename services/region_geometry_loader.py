"""Central geometry loading for imported and procedural CAD regions."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from services.import_geometry import ImportedGeometry, load_imported_geometry
from services.region_geometry_constants import REGION_GEOMETRY_AXIS_BOX


def load_region_geometry(recipe, import_loader=load_imported_geometry) -> ImportedGeometry:
    """Load one recipe through its canonical geometry source."""
    spec = getattr(recipe, "geometry", None)
    geometry = _procedural_geometry(spec) if spec is not None else import_loader(str(recipe.input))
    return _scaled_geometry(geometry, float(getattr(recipe, "input_unit_scale", 1.0) or 1.0))


def region_geometry_bounds(recipe) -> tuple[np.ndarray, np.ndarray]:
    """Return minimum and maximum XYZ coordinates for a recipe."""
    bounds = np.asarray(load_region_geometry(recipe).mesh.bounds, dtype=float)
    return bounds[[0, 2, 4]], bounds[[1, 3, 5]]


def region_geometry_cache_key(recipe) -> tuple:
    """Return a stable diagnostic cache key for one region geometry."""
    spec = getattr(recipe, "geometry", None)
    if spec is not None:
        return (spec.kind, spec.bounds_min, spec.bounds_max)
    return _file_cache_key(str(getattr(recipe, "input", "") or ""))


def _procedural_geometry(spec) -> ImportedGeometry:
    if spec.kind != REGION_GEOMETRY_AXIS_BOX:
        raise ValueError(f"Unsupported region geometry kind: {spec.kind}")
    import pyvista as pv

    mesh = pv.Box(bounds=_pyvista_bounds(spec)).triangulate().clean()
    return ImportedGeometry(f"generated:{spec.kind}", "Generated Axis Box", mesh)


def _pyvista_bounds(spec) -> tuple[float, ...]:
    mins, maxs = spec.bounds_min, spec.bounds_max
    return (mins[0], maxs[0], mins[1], maxs[1], mins[2], maxs[2])


def _scaled_geometry(geometry: ImportedGeometry, scale: float) -> ImportedGeometry:
    if abs(scale - 1.0) <= np.finfo(float).eps:
        return geometry
    mesh = geometry.mesh.copy(deep=True)
    mesh.points = np.asarray(mesh.points, dtype=np.float32) * scale
    return ImportedGeometry(geometry.path, geometry.name, mesh)


def _file_cache_key(path: str) -> tuple:
    try:
        stat = Path(path).stat()
        return (str(Path(path).resolve()), int(stat.st_mtime_ns), int(stat.st_size))
    except OSError:
        return (path, 0, 0)
