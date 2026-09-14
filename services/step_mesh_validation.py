"""Validate mesh inputs without deleting malformed or duplicate triangles."""

import numpy as np
import trimesh
from core.mesh_vertex_indexing import weld_exact_mesh_vertices

from services.result import Result
from services.step_geometry_constants import STEP_EMPTY_ERROR
from services.step_mesh_diagnostics import step_mesh_input_error


def validated_step_mesh(vertices, faces) -> Result:
    """Validate indexed triangles before invoking the native CAD kernel."""
    vertices, faces = np.asarray(vertices), np.asarray(faces)
    if not vertices.size or not faces.size:
        return Result.fail(STEP_EMPTY_ERROR)
    error = step_mesh_input_error(vertices, faces)
    if error:
        return Result.fail(error)
    vertices, faces = weld_exact_mesh_vertices(vertices, faces)
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    return Result.ok(mesh)
