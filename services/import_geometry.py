from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv

_log = logging.getLogger(__name__)


@dataclass
class ImportedGeometry:
    path: str
    name: str
    mesh: pv.PolyData


def load_imported_geometry(path: str) -> ImportedGeometry:
    mesh = pv.read(path)
    if not isinstance(mesh, pv.PolyData):
        mesh = mesh.extract_surface()
    mesh = mesh.triangulate().clean()
    if mesh.n_points == 0:
        raise ValueError("Imported geometry is empty.")
    return ImportedGeometry(
        path=str(Path(path)),
        name=Path(path).name,
        mesh=mesh,
    )


def fit_mesh_to_box(mesh: pv.PolyData, lengths: np.ndarray) -> pv.PolyData:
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


def build_imported_boundary(
    imported_geometry: ImportedGeometry,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_padding: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, pv.PolyData]:
    fitted_mesh = fit_mesh_to_box(imported_geometry.mesh, lengths)
    padding = max(float(boundary_padding), 0.0)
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
