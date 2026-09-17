"""Round panel-to-core concave corners using physical voxel distances."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt

from services.sandwich_rounding_constants import ROUNDING_HALF_CELL


def rounded_sandwich_union(
    core: np.ndarray, panel: np.ndarray, coordinates: tuple | list,
    radius: float, footprint: np.ndarray | None = None,
) -> np.ndarray:
    """Fuse touching solids and add fillets without removing existing material."""
    combined = _connected_union(core, panel, coordinates)
    if radius <= 0 or not np.any(core < 0):
        return combined
    spacing = _grid_spacing(coordinates)
    distance = distance_transform_edt(core >= 0, sampling=spacing)
    distance = np.maximum(distance - min(spacing) * ROUNDING_HALF_CELL, 0)
    corridor = (core >= 0) & (panel >= 0) & (distance < radius) & (panel < radius)
    fillet = radius - np.hypot(radius - distance, radius - panel)
    if footprint is not None:
        fillet = np.maximum(fillet, footprint)
    return np.where(corridor, np.minimum(combined, fillet), combined).astype(combined.dtype)


def _connected_union(core, panel, coordinates):
    combined = np.minimum(core, panel)
    contact = (core == 0) & (panel == 0)
    if not np.any(contact):
        return combined
    # An internal shared zero plane is solid, not two coincident mesh skins.
    contact &= binary_erosion(combined <= 0)
    if np.any(contact):
        combined[contact] = -min(_grid_spacing(coordinates)) * ROUNDING_HALF_CELL
    return combined


def _grid_spacing(coordinates: tuple | list) -> tuple[float, ...]:
    spacing = []
    for axis, coordinate in enumerate(coordinates):
        differences = np.diff(coordinate, axis=axis)
        spacing.append(float(np.max(np.abs(differences))) if differences.size else 1.0)
    return tuple(spacing)


def sandwich_footprint(
    coordinates: tuple | list, lengths: tuple | list, boundary_type: str,
    radius_value: float, axis: str,
) -> np.ndarray:
    """Return the lateral boundary that fillets must not cross."""
    from services.model_service_fields import _footprint_boundary_field
    from services.sandwich_axis import sandwich_axis_index

    lateral = [index for index in range(3) if index != sandwich_axis_index(axis)]
    return _footprint_boundary_field(
        coordinates[lateral[0]], coordinates[lateral[1]],
        [lengths[lateral[0]], lengths[lateral[1]], lengths[sandwich_axis_index(axis)]],
        boundary_type, radius_value,
    )
