"""User-controlled cubic HEX8 grid planning with bounded native solver resources."""
from dataclasses import dataclass
from math import ceil, prod

import numpy as np

from services.result import Result
from services.topology_models import (
    MAX_GRID_CELLS, MAX_GRID_DOFS, MAX_RESOLUTION, MESH_AUTOMATIC,
    MESH_ELEMENT_SIZE, TOPOLOGY_MESH_MODES,
)


@dataclass(frozen=True)
class TopologyMeshPlan:
    """Predicted enclosing grid, before clipping it to the source solid."""

    spacing: float
    shape: tuple[int, int, int]
    resolution: int
    adjusted: bool

    @property
    def cell_count(self):
        """Return the maximum number of solid cells in the enclosing grid."""
        return prod(self.shape)


def validate_mesh_settings(settings):
    """Validate manual controls independently of material and load settings."""
    if settings.mesh_mode not in {value for _, value in TOPOLOGY_MESH_MODES}:
        return "Select a supported mesh control method."
    if not np.isfinite(settings.element_size) or settings.element_size <= 0:
        return "Element size must be a positive finite value in mm."
    if not np.isfinite(settings.min_thickness_cells) or int(settings.min_thickness_cells) != settings.min_thickness_cells or not 2 <= settings.min_thickness_cells <= 8:
        return "Minimum elements through thickness must be an integer between 2 and 8."
    if not np.isfinite(settings.resolution) or int(settings.resolution) != settings.resolution or not 4 <= settings.resolution <= MAX_RESOLUTION:
        return f"Resolution must be an integer between 4 and {MAX_RESOLUTION}."
    return None


def plan_topology_mesh(bounds, settings):
    """Honor manual sizes exactly and reject unsafe or unresolved grids before allocation."""
    error = validate_mesh_settings(settings)
    if error:
        return Result.fail(error)
    limits = np.asarray(bounds, dtype=float)
    if limits.shape != (6,) or not np.all(np.isfinite(limits)):
        return Result.fail("Source bounds must contain finite XYZ limits.")
    lengths = np.diff(limits.reshape(3, 2), axis=1).ravel()
    if np.any(lengths <= 0):
        return Result.fail("The source must enclose a three-dimensional solid.")
    longest, shortest = float(lengths.max()), float(lengths.min())
    maximum_size = shortest / settings.min_thickness_cells
    if maximum_size <= 0 or not np.isfinite(longest / maximum_size):
        return Result.fail("Source dimensions exceed the supported mesh range.")
    required = ceil(longest / maximum_size)
    resolution = settings.resolution
    if settings.mesh_mode == MESH_ELEMENT_SIZE:
        spacing = settings.element_size
        if longest / spacing > MAX_GRID_CELLS:
            return Result.fail("Mesh is too fine. Increase element size.")
        resolution = ceil(longest / spacing)
    else:
        if settings.mesh_mode == MESH_AUTOMATIC:
            resolution = max(resolution, required)
        spacing = longest / resolution
    if spacing > maximum_size * (1 + np.finfo(np.float32).eps):
        return Result.fail(f"Mesh is too coarse for {settings.min_thickness_cells} elements through thickness. Use element size <= {maximum_size:.6g} mm or axis resolution >= {required}.")
    if settings.mesh_mode != MESH_ELEMENT_SIZE and resolution > MAX_RESOLUTION:
        return Result.fail(f"This thin solid needs at least {required} cells along its longest axis; the current limit is {MAX_RESOLUTION}. Use Element size for a manual grid within the cell budget.")
    counts = np.ceil(lengths / spacing)
    if np.any(counts > MAX_GRID_CELLS):
        return Result.fail("Mesh is too fine. Increase element size or reduce axis resolution.")
    shape = tuple(int(value) for value in counts)
    if prod(shape) > MAX_GRID_CELLS or 3 * prod(value + 1 for value in shape) > MAX_GRID_DOFS:
        return Result.fail(f"Mesh exceeds the {MAX_GRID_CELLS:,}-cell solver budget. Increase element size or reduce axis resolution.")
    adjusted = settings.mesh_mode == MESH_AUTOMATIC and resolution != settings.resolution
    return Result.ok(TopologyMeshPlan(float(spacing), shape, resolution, adjusted))
