"""Round panel-to-core concave corners using physical voxel distances."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt

from services.sandwich_rounding_constants import ROUNDING_HALF_CELL, ROUNDING_WINDOW_EXTRA_CELLS


def rounded_sandwich_union(
    core: np.ndarray, panel: np.ndarray, coordinates: tuple | list,
    radius: float, footprint: np.ndarray | None = None,
) -> np.ndarray:
    """Fuse touching solids and add fillets without removing existing material."""
    from core.tiled_generation_context import tiled_generation_state

    tiled=tiled_generation_state()
    if tiled is not None:
        return tiled.rounded_union(core,panel,coordinates,radius,footprint)
    combined = _connected_union(core, panel, coordinates)
    if radius <= 0 or not np.any(core < 0):
        return combined
    spacing = _grid_spacing(coordinates)
    window = _rounding_window(panel, radius, spacing)
    if window is None:
        return combined
    core, panel = core[window], panel[window]
    if not np.any(core < 0):
        return combined
    distance = distance_transform_edt(core >= 0, sampling=spacing)
    distance = np.maximum(distance - min(spacing) * ROUNDING_HALF_CELL, 0)
    corridor = (core >= 0) & (panel >= 0) & (distance < radius) & (panel < radius)
    fillet = radius - np.hypot(radius - distance, radius - panel)
    if footprint is not None:
        fillet = np.maximum(fillet, np.broadcast_to(footprint, combined.shape)[window])
    local = combined[window]
    combined[window] = np.where(corridor, np.minimum(local, fillet), local).astype(combined.dtype)
    return combined


def _rounding_window(panel: np.ndarray, radius: float, spacing: tuple) -> tuple | None:
    """Return the box where fillets can form, or None when no voxel is near a panel.

    Fillets only exist where panel < radius, and they depend only on core solids
    closer than radius plus half a cell. Expanding the near-panel bounding box by
    radius plus one cell per axis therefore gives the same distances (and the same
    result) as transforming the whole block, while blocks away from the panels
    skip the distance transform entirely.
    """
    near = panel < radius
    window = []
    for axis in range(near.ndim):
        others = tuple(index for index in range(near.ndim) if index != axis)
        hits = np.flatnonzero(np.any(near, axis=others))
        if hits.size == 0:
            return None
        margin = int(np.ceil((radius + max(spacing)) / spacing[axis])) + ROUNDING_WINDOW_EXTRA_CELLS
        window.append(slice(max(int(hits[0]) - margin, 0), min(int(hits[-1]) + 1 + margin, near.shape[axis])))
    return tuple(window)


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
    values: dict | None = None,
) -> np.ndarray:
    """Return the lateral boundary that fillets must not cross."""
    from services.sandwich_dimensions import panel_footprint

    return panel_footprint(coordinates, lengths, boundary_type, radius_value, axis, values or {})
