from __future__ import annotations

"""Export triangle surfaces for CFD preprocessing workflows."""

from pathlib import Path

import meshio
import numpy as np

_TRIANGLE_CELL_TYPE = "triangle"
_FLUENT_FILE_FORMAT = "ansys"


def export_fluent_surface_mesh(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write a Fluent legacy MSH surface mesh for later volume meshing."""
    _surface_mesh(vertices, faces).write(path, file_format=_FLUENT_FILE_FORMAT, binary=False)
def _surface_mesh(vertices: np.ndarray, faces: np.ndarray) -> meshio.Mesh:
    cells = [(_TRIANGLE_CELL_TYPE, np.asarray(faces, dtype=np.int32))]
    return meshio.Mesh(np.asarray(vertices, dtype=np.float64), cells)
