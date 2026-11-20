"""Mesh and geometry settings, validation, and finite-element mesh data."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv

from .structure_library import (
    ALL_STRUCTURES_BY_FAMILY,
    STRUCTURE_FAMILIES,
    TPMS_MORPHOLOGIES,
    resolve_family_and_name,
)


MIN_MESH_INPUT_MM = 0.001
TETRAHEDRAL_MESH_TYPES = ("TET10", "TET4")
MESH_TYPES = ("HEX8", "HEX20", *TETRAHEDRAL_MESH_TYPES)
# VTK ordering of midside nodes, expressed as corner pairs.
HEX_EDGES = (
    (0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
)
TET_EDGES = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))
NUMERIC_GEOMETRY_FIELDS = ("size", "cell_size", "solid_fraction")
GEOMETRY_FIELDS = (
    "stl_resolution",
    "test_profile", "specimen_architecture", "core_fraction",
    "imported_geometry_path",
    "imported_geometry_name",
    "imported_geometry_role",
    "mesh_resolution",
    "mesh_type",
    "tetra_strategy",
    "local_mesh_size",
    "structure_family",
    "structure_name",
    "tpms_morphology",
    "random_seed",
    *NUMERIC_GEOMETRY_FIELDS,
)


@dataclass(frozen=True)
class MeshSettings:
    test_profile: str = "custom"
    specimen_architecture: str = "solid"
    core_fraction: float = 100.0
    size: float = 6.0
    cell_size: float = 3.0
    solid_fraction: float = 30.0
    stl_resolution: float | None = None
    mesh_resolution: float = 0.2
    mesh_type: str = "HEX8"
    local_mesh_size: float = 0.050
    structure_family: str = "tpms"
    structure_name: str = "Gyroid"
    tpms_morphology: str = "sheet"
    random_seed: int = 42
    tetra_strategy: str = "auto"
    imported_geometry_path: str = ""
    imported_geometry_name: str = ""
    imported_geometry_role: str = "compression"

    @property
    def surface_resolution(self) -> float:
        """Reference sampling, independent of all FE mesh settings."""
        if self.stl_resolution is not None:
            return self.stl_resolution
        return self.automatic_surface_resolution

    @property
    def automatic_surface_resolution(self) -> float:
        """Automatic reference sampling based on geometry features.

        Resolve each period with at least 80 intervals. Sheets and porous walls
        become thin approximately in proportion to phase fraction; strut/network
        thickness scales approximately with its square root. Resolve both solid
        and void features, including small pores at high solid fractions.
        """
        if self.test_profile != 'custom':
            from .standard_tests import profile
            minimum_dimension = min(profile(self).dimensions)
            return (min(minimum_dimension / 16, self.cell_size / 20)
                    if self.specimen_architecture != 'solid' else minimum_dimension / 16)
        phase = min(self.solid_fraction, 100 - self.solid_fraction) / 100
        walls = self.structure_family == "porous" or (
            self.structure_family == "tpms" and self.tpms_morphology == "sheet"
        )
        feature_scale = phase if walls else np.sqrt(phase)
        return self.cell_size / max(80, 12 / feature_scale)


def validate_geometry(settings: MeshSettings, *, include_mesh: bool = True) -> list[str]:
    """Validate shape/dimensions, optionally including FE requirements.

    Planning and surface previews use include_mesh=False. Volume generation
    uses the full validation.
    """
    from .standard_tests import validate_profile, profile
    errors = validate_profile(settings, include_mesh=include_mesh)
    if settings.stl_resolution is not None and (
        not is_finite_number(settings.stl_resolution) or settings.stl_resolution <= 0
    ):
        errors.append('STL surface resolution must be positive and finite (mm).')
    if settings.imported_geometry_path:
        if settings.imported_geometry_role not in ("compression", "general"):
            errors.append('Unsupported imported geometry role.')
        if not isinstance(settings.imported_geometry_path, str) or not Path(settings.imported_geometry_path).is_file():
            errors.append('Imported geometry file is missing. Import the geometry again.')
        if include_mesh and settings.mesh_type not in TETRAHEDRAL_MESH_TYPES:
            errors.append('Imported geometry requires TET4 or TET10 elements.')
        if include_mesh and settings.tetra_strategy == 'periodic':
            errors.append('Imported geometry requires Auto or Netgen meshing.')
        for name in (('size', 'mesh_resolution', 'local_mesh_size') if include_mesh else ('size',)):
            if not is_finite_number(getattr(settings, name)) or getattr(settings, name) <= 0:
                errors.append(f'{name} must be positive and finite.')
        if include_mesh and not errors and settings.local_mesh_size > settings.mesh_resolution:
            errors.append('Local mesh size must not exceed the global FE mesh size.')
        return errors
    if (
        not isinstance(settings.structure_family, str)
        or settings.structure_family not in STRUCTURE_FAMILIES
    ):
        errors.append("Unsupported structure family.")
    else:
        _, resolved_name = resolve_family_and_name(
            settings.structure_family, settings.structure_name
        )
        valid_names = ALL_STRUCTURES_BY_FAMILY[settings.structure_family]
        if (
            not isinstance(settings.structure_name, str)
            or resolved_name not in valid_names
            or (
                settings.structure_name not in valid_names
                and resolved_name != settings.structure_name
            )
        ):
            errors.append(
                f"Unsupported structure '{settings.structure_name}' for family '{settings.structure_family}'."
            )
    if (
        not isinstance(settings.tpms_morphology, str)
        or settings.tpms_morphology not in TPMS_MORPHOLOGIES
    ):
        errors.append("Unsupported structure morphology.")
    if isinstance(settings.random_seed, bool) or not isinstance(settings.random_seed, int):
        errors.append("random_seed must be an integer.")
    if include_mesh and settings.mesh_type not in MESH_TYPES:
        errors.append("Unsupported FE mesh type.")
    if include_mesh and settings.tetra_strategy not in ("auto", "netgen", "periodic"):
        errors.append("Unsupported tetrahedral mesh strategy.")
    numeric_fields = (*NUMERIC_GEOMETRY_FIELDS, "mesh_resolution", "local_mesh_size") if include_mesh else NUMERIC_GEOMETRY_FIELDS
    for name in numeric_fields:
        value = getattr(settings, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
            errors.append(f"{name} must be a finite number.")
        elif value <= 0:
            errors.append(f"{name} must be positive.")
    if errors:
        return errors
    if profile(settings):
        p = profile(settings)
        if include_mesh and settings.mesh_type in TETRAHEDRAL_MESH_TYPES:
            if settings.local_mesh_size > settings.mesh_resolution:
                errors.append('Local mesh size must not exceed the global mesh size.')
        elif include_mesh:
            divisions = np.ceil(np.array(p.dimensions)/settings.mesh_resolution)
            if np.min(divisions) < 4:
                errors.append('Standard specimen needs at least four elements through its thickness. Adjust global mesh size.')
        if settings.solid_fraction >= 100:
            errors.append('Pore solid fraction must be below 100%; select Solid specimen for a solid coupon.')
        return errors
    if settings.solid_fraction >= 100:
        errors.append("Solid fraction must be between 0 and 100%.")
    if settings.cell_size > settings.size:
        errors.append("Period / characteristic size must not exceed cube size.")
    if include_mesh and settings.mesh_type not in TETRAHEDRAL_MESH_TYPES:
        n = int(np.ceil(settings.size / settings.mesh_resolution))
        if n < 4:
            errors.append("FE mesh requires at least 4 subdivisions per axis.")
        count = round(n**3 * settings.solid_fraction / 100)
        if count < 1:
            errors.append("FE mesh requires at least one solid element.")
    elif include_mesh and settings.local_mesh_size > settings.mesh_resolution:
        errors.append(f"Local {settings.mesh_type} size must not exceed the global FE mesh size.")
    if errors:
        return errors
    return errors


def is_finite_number(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and np.isfinite(value)


def require_geometry(settings: MeshSettings, *, include_mesh: bool = True) -> None:
    errors = validate_geometry(settings, include_mesh=include_mesh)
    if errors:
        raise ValueError("\n".join(errors))


@dataclass
class FEMesh:
    grid: pv.UnstructuredGrid
    spacing: float
    subdivisions: int | None
    fraction: float
    components: int
    bottom_ids: np.ndarray
    top_ids: np.ndarray
    removed_grid: pv.UnstructuredGrid
    original_components: int
    candidate_elements: int

    @property
    def solve_errors(self) -> list[str]:
        errors = []
        if self.components != 1:
            errors.append(f"FE solid has {self.components} face-connected components. Refine the mesh.")
        if not self.bottom_ids.size or not self.top_ids.size:
            errors.append("FE solid must intersect both top and bottom faces.")
        return errors
