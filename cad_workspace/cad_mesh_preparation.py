"""Rust-first preparation of OpenCascade tessellation for VTK rendering."""

from __future__ import annotations

import numpy as np

from core.rust_backend import RustGridBackend

from .constants import (
    CAD_MESH_WELD_DECIMALS, FALLBACK_MESH_BACKEND_LABEL, RUST_MESH_BACKEND_LABEL,
)
from .models import PreparedCadMesh


class CadMeshPreparationService:
    """Compact CAD tessellation with Rust and retain a safe native fallback."""

    def __init__(self, rust_backend: RustGridBackend) -> None:
        self.rust_backend = rust_backend

    def prepare(self, vertices, faces) -> PreparedCadMesh:
        """Return contiguous indexed arrays with backend provenance."""
        arrays = _mesh_arrays(vertices, faces)
        welded = self.rust_backend.weld_vertices(*arrays, CAD_MESH_WELD_DECIMALS)
        if welded is None:
            return PreparedCadMesh(*arrays, FALLBACK_MESH_BACKEND_LABEL)
        return PreparedCadMesh(*welded, RUST_MESH_BACKEND_LABEL)


def _mesh_arrays(vertices, faces) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.ascontiguousarray(vertices, dtype=np.float32),
        np.ascontiguousarray(faces, dtype=np.int32),
    )

