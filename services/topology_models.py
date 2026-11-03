"""Inputs and results for general solid topology optimization (mm, N, MPa)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

TOPOLOGY_MODE = "Topology Optimization"
TOPOLOGY_TAB = "topology"
REGION_KINDS = ("Fixed", "Force", "Preserve", "Exclude")
COORDINATE_SELECTION = "Coordinates"
POINT_SELECTION = "Point"
LINE_SELECTION = "Line"
SURFACE_SELECTION = "Surface"
TOPOLOGY_SELECTION_MODES = (COORDINATE_SELECTION, POINT_SELECTION, LINE_SELECTION, SURFACE_SELECTION)
MAX_RESOLUTION = 128
MAX_GRID_CELLS = 32768
MAX_GRID_DOFS = 200000
MESH_AUTOMATIC = "automatic"
MESH_ELEMENT_SIZE = "element_size"
MESH_AXIS_RESOLUTION = "axis_resolution"
TOPOLOGY_MESH_MODES = (("Automatic", MESH_AUTOMATIC), ("Element size", MESH_ELEMENT_SIZE), ("Axis resolution", MESH_AXIS_RESOLUTION))
MIN_DENSITY = 0.001
DENSITY_THRESHOLD = 0.5


@dataclass(frozen=True)
class TopologyRegion:
    """Coordinate box or source entities selecting boundary nodes/design cells."""

    kind: str
    bounds: tuple[float, ...]
    force: tuple[float, float, float] = (0.0, 0.0, -100.0)
    selection: str = COORDINATE_SELECTION
    point_ids: tuple[int, ...] = ()
    edges: tuple[tuple[int, int], ...] = ()
    face_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class TopologySettings:
    """Single-load-case, isotropic linear elastic SIMP settings."""

    young: float = 210000.0
    poisson: float = 0.3
    mass_density: float = 7.85e-3  # g/mm^3
    volume_fraction: float = 0.4
    resolution: int = 16
    iterations: int = 60
    filter_radius: float = 1.5  # cell widths
    change_tolerance: float = 0.01
    mesh_mode: str = MESH_AUTOMATIC
    element_size: float = 1.0
    min_thickness_cells: int = 2


@dataclass
class TopologyDomain:
    """Compact HEX8 grid and boundary conditions for one imported solid."""

    mesh: Any
    cells: np.ndarray
    points: np.ndarray
    dofs: np.ndarray
    fixed: np.ndarray
    force: np.ndarray
    passive: np.ndarray
    centers: np.ndarray
    spacing: float
    grid_indices: np.ndarray
    grid_shape: tuple[int, ...]


@dataclass
class TopologyOutput:
    """Density preview and independently reanalyzed binary output, if connected."""

    density_mesh: Any
    surface: Any | None
    densities: np.ndarray
    history: list[tuple[int, float, float]] = field(default_factory=list)
    initial_compliance: float = 0.0
    final_compliance: float | None = None
    max_displacement: float | None = None
    retained_fraction: float = 0.0
    mass_grams: float = 0.0
    converged: bool = False
    message: str = ""
