"""Bridge exact in-memory CAD bodies to the existing TPMS domain sampler."""

from __future__ import annotations

import numpy as np
import pyvista as pv

from services.import_geometry import ImportedGeometry, build_imported_boundary
from services.result import Result

from .cad_kernel import CadSurfaceTessellator
from .constants import IN_MEMORY_CAD_PATH_PREFIX


class CadTpmsBridge:
    """Derive TPMS sampling data without replacing the source BRep."""

    def __init__(self, cad_kernel: CadSurfaceTessellator) -> None:
        self.cad_kernel = cad_kernel

    def to_imported_geometry(self, shape: object, name: str) -> Result[ImportedGeometry]:
        """Convert one exact body to the canonical derived region surface."""
        tessellation = self.cad_kernel.tessellate(shape)
        if not tessellation.is_success or tessellation.value is None:
            return Result.fail(tessellation.error or "CAD tessellation failed.")
        vertices, faces = tessellation.value
        mesh = pv.PolyData(vertices, _pyvista_faces(faces)).triangulate().clean()
        return Result.ok(ImportedGeometry(f"{IN_MEMORY_CAD_PATH_PREFIX}{name}", name, mesh))

    def sample_boundary(self, shape: object, name: str, coordinates: tuple, lengths: np.ndarray) -> Result[tuple]:
        """Sample the CAD body through the canonical imported-domain pipeline."""
        geometry = self.to_imported_geometry(shape, name)
        if not geometry.is_success or geometry.value is None:
            return Result.fail(geometry.error or "CAD domain conversion failed.")
        try:
            return Result.ok(build_imported_boundary(geometry.value, *coordinates, lengths))
        except Exception as error:
            return Result.fail(f"CAD domain sampling failed: {error}")


def _pyvista_faces(faces: np.ndarray) -> np.ndarray:
    sizes = np.full((len(faces), 1), 3, dtype=np.int32)
    return np.hstack((sizes, np.asarray(faces, dtype=np.int32))).ravel()

