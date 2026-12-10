"""Backend-neutral contract for exact CAD operations."""

from __future__ import annotations

from typing import Protocol

import numpy as np

from services.result import Result

from .cad_boolean_operation import CadBooleanOperation
from .cad_topology_mesh import CadTopologyMesh
from .models import SketchProfile


class CadSurfaceTessellator(Protocol):
    """Derive an indexed surface for mesh exports and sampling."""

    def tessellate(self, shape: object) -> Result[tuple[np.ndarray, np.ndarray]]:
        """Create an indexed render mesh without replacing the exact BRep."""


class CadTopologyTessellator(Protocol):
    """Derive a render surface with exact face identifiers."""

    def tessellate_topology(self, shape: object) -> Result[CadTopologyMesh]:
        """Create a render mesh mapped to exact BRep face identifiers."""


class CadKernel(CadSurfaceTessellator, CadTopologyTessellator, Protocol):
    """Define the exact-CAD boundary consumed by the workspace."""

    def warmup(self) -> None:
        """Load expensive backend modules before the first command."""

    def create_box(self, width_mm: float, depth_mm: float, height_mm: float) -> Result[object]:
        """Create an exact rectangular BRep solid."""

    def create_cylinder(self, radius_mm: float, height_mm: float) -> Result[object]:
        """Create an exact cylindrical BRep solid."""

    def create_sphere(self, radius_mm: float) -> Result[object]:
        """Create an exact spherical BRep solid."""

    def translate(self, shape: object, offset_mm: tuple[float, float, float]) -> Result[object]:
        """Translate an exact BRep solid in model coordinates."""

    def boolean(self, left: object, right: object, operation: CadBooleanOperation) -> Result[object]:
        """Apply an exact BRep Boolean operation to two solids."""

    def extrude(self, profile: SketchProfile, depth_mm: float, base_shape: object | None) -> Result[object]:
        """Create or add an extruded profile."""

    def cut(self, base_shape: object, profile: SketchProfile, depth_mm: float) -> Result[object]:
        """Subtract an extruded profile from a solid."""

    def fillet(self, base_shape: object, radius_mm: float) -> Result[object]:
        """Round the selected solid edges."""

    def chamfer(self, base_shape: object, distance_mm: float) -> Result[object]:
        """Chamfer the selected solid edges."""

    def revolve(self, profile: SketchProfile, angle_degrees: float) -> Result[object]:
        """Revolve a closed profile around the sketch Y axis."""

    def sweep(self, profile: SketchProfile, path_length_mm: float, path_rise_mm: float) -> Result[object]:
        """Sweep a closed profile along a three-point arc."""

    def loft(self, profile: SketchProfile, height_mm: float, scale: float) -> Result[object]:
        """Loft between the profile and a scaled offset profile."""

    def shell(self, shape: object, thickness_mm: float, face_identifier: int) -> Result[object]:
        """Remove one mapped BRep face and create an inward shell."""

    def linear_pattern(
        self, shape: object, count: int, spacing_mm: tuple[float, float, float],
    ) -> Result[object]:
        """Fuse translated copies of an exact BRep body."""

    def validate(self, shape: object) -> Result[None]:
        """Verify that a backend shape is a valid BRep."""
