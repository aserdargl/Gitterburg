from __future__ import annotations

import logging
from dataclasses import dataclass
from hashlib import blake2b
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pyvista as pv

from services.import_geometry_constants import (
    IMPORT_GEOMETRY_3MF_EXTENSION,
    IMPORT_GEOMETRY_IGES_EXTENSIONS,
    IMPORT_GEOMETRY_STEP_EXTENSIONS,
)

_log = logging.getLogger(__name__)
_BOUNDARY_CACHE_LIMIT = 8
_BOUNDARY_CACHE: dict[tuple, tuple[np.ndarray, np.ndarray, Any]] = {}


@dataclass
class ImportedGeometry:
    path: str
    name: str
    mesh: Any
    step_native_source: object | None = None


def load_imported_geometry(path: str, brep_deflection: float | None = None) -> ImportedGeometry:
    """Load supported CAD-region mesh files into a cleaned PyVista surface.

    ``brep_deflection`` overrides the STEP/IGES tessellation linear deflection
    (mm); when ``None`` the saved import setting is used.
    """
    source = Path(path)
    if source.suffix.lower() in IMPORT_GEOMETRY_STEP_EXTENSIONS + IMPORT_GEOMETRY_IGES_EXTENSIONS:
        return _load_native_geometry(source, brep_deflection)
    mesh = _clean_imported_surface(_read_imported_mesh(source, brep_deflection))
    return ImportedGeometry(
        path=str(source),
        name=source.name,
        mesh=mesh,
    )


def _load_native_geometry(source, brep_deflection):
    from services.step_geometry_reader import _load_step_shape
    from services.iges_geometry_reader import _load_iges_shape
    from services.brep_tessellation import tessellate_shape
    from services.step_native_kernel import snapshot_brep
    from services.step_native_source import StepNativeSource, mesh_fingerprint

    reader = _load_step_shape if source.suffix.lower() in IMPORT_GEOMETRY_STEP_EXTENSIONS else _load_iges_shape
    shape = reader(source)
    vertices, faces = tessellate_shape(shape, _resolve_brep_deflection(brep_deflection))
    mesh = _clean_imported_surface(pv.PolyData(vertices, _pyvista_faces(faces)))
    fingerprint = mesh_fingerprint(mesh.points, mesh.faces.reshape(-1, 4)[:, 1:])
    native = StepNativeSource("brep", snapshot_brep(shape), fingerprint)
    return ImportedGeometry(str(source), source.name, mesh, native)


def _read_imported_mesh(path: Path, brep_deflection: float | None = None) -> Any:
    suffix = path.suffix.lower()
    if suffix == IMPORT_GEOMETRY_3MF_EXTENSION:
        return _read_3mf_mesh(path)
    if suffix in IMPORT_GEOMETRY_STEP_EXTENSIONS:
        return _read_step_mesh(path, brep_deflection)
    if suffix in IMPORT_GEOMETRY_IGES_EXTENSIONS:
        return _read_iges_mesh(path, brep_deflection)
    return pv.read(str(path))


def _resolve_brep_deflection(brep_deflection: float | None) -> float:
    if brep_deflection is not None:
        return brep_deflection
    from services.brep_import_settings import load_brep_linear_deflection

    return load_brep_linear_deflection()


def _read_step_mesh(path: Path, brep_deflection: float | None = None) -> Any:
    from services.step_geometry_reader import read_step_geometry

    vertices, faces = read_step_geometry(path, _resolve_brep_deflection(brep_deflection))
    return pv.PolyData(vertices, _pyvista_faces(faces))


def _read_iges_mesh(path: Path, brep_deflection: float | None = None) -> Any:
    from services.iges_geometry_reader import read_iges_geometry

    vertices, faces = read_iges_geometry(path, _resolve_brep_deflection(brep_deflection))
    return pv.PolyData(vertices, _pyvista_faces(faces))


def _read_3mf_mesh(path: Path) -> Any:
    vertices, faces = _load_3mf_arrays(path)
    return pv.PolyData(vertices, _pyvista_faces(faces))


def _load_3mf_arrays(path: Path) -> tuple[np.ndarray, np.ndarray]:
    vertex_blocks: list[np.ndarray] = []
    face_blocks: list[np.ndarray] = []
    with ZipFile(path) as package:
        for name in _model_part_names(package):
            _append_3mf_model_blocks(package.read(name), vertex_blocks, face_blocks)
    if not vertex_blocks or not face_blocks:
        raise ValueError("3MF file does not contain triangle mesh data.")
    return np.vstack(vertex_blocks), np.vstack(face_blocks)


def _model_part_names(package: ZipFile) -> list[str]:
    return [name for name in package.namelist() if name.lower().endswith(".model")]


def _append_3mf_model_blocks(data: bytes, vertex_blocks: list[np.ndarray], face_blocks: list[np.ndarray]) -> None:
    root = ElementTree.fromstring(data)
    for mesh in root.findall(".//{*}mesh"):
        vertices = _mesh_vertices(mesh)
        faces = _mesh_faces(mesh)
        if len(vertices) and len(faces):
            face_blocks.append(faces + sum(len(block) for block in vertex_blocks))
            vertex_blocks.append(vertices)


def _mesh_vertices(mesh: ElementTree.Element) -> np.ndarray:
    rows = [
        [float(vertex.get(axis, "0")) for axis in ("x", "y", "z")]
        for vertex in mesh.findall("./{*}vertices/{*}vertex")
    ]
    return np.asarray(rows, dtype=np.float32)


def _mesh_faces(mesh: ElementTree.Element) -> np.ndarray:
    rows = [
        [int(triangle.get(axis, "0")) for axis in ("v1", "v2", "v3")]
        for triangle in mesh.findall("./{*}triangles/{*}triangle")
    ]
    return np.asarray(rows, dtype=np.int32)


def _pyvista_faces(faces: np.ndarray) -> np.ndarray:
    sizes = np.full((len(faces), 1), 3, dtype=np.int32)
    return np.hstack((sizes, faces)).ravel()


def _clean_imported_surface(mesh: Any) -> Any:
    if not isinstance(mesh, pv.PolyData):
        mesh = mesh.extract_surface()
    mesh = mesh.triangulate().clean()
    if mesh.n_points == 0:
        raise ValueError("Imported geometry is empty.")
    return mesh


def fit_mesh_to_box(mesh: Any, lengths: np.ndarray) -> Any:
    fitted = mesh.copy(deep=True)
    bounds = np.array(fitted.bounds, dtype=float)
    mins = np.array([bounds[0], bounds[2], bounds[4]], dtype=float)
    maxs = np.array([bounds[1], bounds[3], bounds[5]], dtype=float)
    size = np.maximum(maxs - mins, 1e-9)

    uniform_scale = float(np.min(np.array(lengths, dtype=float) / size))
    fitted.points = (fitted.points - mins) * uniform_scale

    scaled_bounds = np.array(fitted.bounds, dtype=float)
    scaled_size = np.array(
        [scaled_bounds[1] - scaled_bounds[0], scaled_bounds[3] - scaled_bounds[2], scaled_bounds[5] - scaled_bounds[4]],
        dtype=float,
    )
    translation = (np.array(lengths, dtype=float) - scaled_size) / 2.0
    fitted.points = fitted.points + translation
    return fitted


def clear_imported_boundary_cache() -> None:
    """Clear cached imported boundary masks."""
    _BOUNDARY_CACHE.clear()


def build_imported_boundary(
    imported_geometry: ImportedGeometry,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_padding: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, Any]:
    """Return imported CAD mask/boundary fields with grid-aware caching."""
    padding = max(float(boundary_padding), 0.0)
    key = _boundary_cache_key(imported_geometry, real_x, real_y, real_z, lengths, padding)
    cached = _BOUNDARY_CACHE.get(key)
    if cached is not None:
        return cached
    result = _build_imported_boundary_uncached(imported_geometry, real_x, real_y, real_z, lengths, padding)
    _store_boundary_cache(key, result)
    return result


def _build_imported_boundary_uncached(
    imported_geometry: ImportedGeometry,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    padding: float,
) -> tuple[np.ndarray, np.ndarray, Any]:
    fitted_mesh = fit_mesh_to_box(imported_geometry.mesh, lengths)
    sample_points = np.column_stack([real_x.ravel(), real_y.ravel(), real_z.ravel()])
    cloud = pv.PolyData(sample_points)

    try:
        cloud = cloud.compute_implicit_distance(fitted_mesh, inplace=False)
        distances = np.asarray(cloud["implicit_distance"], dtype=float).reshape(real_x.shape)
        mask = distances <= padding
        boundary_field = distances - padding
    except Exception:
        _log.warning(
            "compute_implicit_distance failed; falling back to select_enclosed_points.",
            exc_info=True,
        )
        enclosed = cloud.select_enclosed_points(fitted_mesh, tolerance=padding, check_surface=False)
        mask = np.asarray(enclosed["SelectedPoints"]).astype(bool).reshape(real_x.shape)
        boundary_field = np.where(mask, -1.0, 1.0)

    if not np.any(mask):
        raise ValueError("Imported geometry does not enclose any sampled points. Increase sample size or mesh density.")
    return mask, boundary_field, fitted_mesh


def _store_boundary_cache(key: tuple, result: tuple[np.ndarray, np.ndarray, Any]) -> None:
    if len(_BOUNDARY_CACHE) >= _BOUNDARY_CACHE_LIMIT:
        del _BOUNDARY_CACHE[next(iter(_BOUNDARY_CACHE))]
    _BOUNDARY_CACHE[key] = result


def _boundary_cache_key(
    imported_geometry: ImportedGeometry,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    padding: float,
) -> tuple:
    return (
        str(imported_geometry.path),
        str(imported_geometry.name),
        _mesh_signature(imported_geometry.mesh),
        _float_tuple(lengths),
        float(padding),
        _axis_signature(real_x[:, 0, 0]),
        _axis_signature(real_y[0, :, 0]),
        _axis_signature(real_z[0, 0, :]),
    )


def _mesh_signature(mesh: Any) -> tuple:
    return (
        _float_tuple(getattr(mesh, "bounds", ())),
        int(getattr(mesh, "n_points", len(getattr(mesh, "points", [])))),
        int(getattr(mesh, "n_cells", 0)),
    )


def _axis_signature(axis: np.ndarray) -> tuple:
    values = np.ascontiguousarray(np.asarray(axis, dtype=np.float32))
    return (tuple(int(v) for v in values.shape), _digest(values))


def _digest(values: np.ndarray) -> str:
    return blake2b(values.view(np.uint8), digest_size=12).hexdigest()


def _float_tuple(values: Any) -> tuple[float, ...]:
    return tuple(float(v) for v in np.asarray(values, dtype=float).reshape(-1))
