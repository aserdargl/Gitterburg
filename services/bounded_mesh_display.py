"""Bounded display geometry while exact production blocks stay on disk."""

import numpy as np
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy

from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import iter_model_mesh_parts

DISPLAY_FACE_BUDGET = 200_000
TRIANGLE_WIDTH = 3


def sampled_progress_chunk(chunk: MeshChunk, face_budget: int) -> MeshChunk:
    """Sample transient progress with work bounded by budget, not block size.

    Quadric decimation of production blocks can take minutes on the GUI thread.
    Progress needs only a bounded indication of occupied space; the completed
    viewport uses the coherent field preview and exports retain every face.
    """
    count = min(max(0, int(face_budget)), len(chunk.faces))
    if not count:
        return MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    indices = np.linspace(0, len(chunk.faces) - 1, count, dtype=np.int64)
    vertices, inverse = np.unique(chunk.faces[indices], return_inverse=True)
    return MeshChunk(np.array(chunk.vertices[vertices]), inverse.reshape(-1, 3).astype(np.int32))


def iter_display_mesh_parts(model):
    """Reduce only disk-backed viewport geometry, preserving production blocks."""
    chunks = getattr(model, "mesh_chunks", ())
    if not isinstance(chunks, DiskMeshChunks):
        yield from iter_model_mesh_parts(model)
        return
    if chunks.face_count <= DISPLAY_FACE_BUDGET:
        for chunk in chunks:
            # PyVista borrows display arrays. Its actors may survive explicit
            # mesh materialization/close, so bounded viewport data must own RAM.
            yield MeshChunk(np.array(chunk.vertices), np.array(chunk.faces))
        return
    preview = getattr(model, "display_mesh", None)
    if preview is not None and len(preview.faces):
        yield _reduced_chunk(preview, DISPLAY_FACE_BUDGET)
        return
    vertices, faces = [], []
    offset = processed = assigned = 0
    for chunk in chunks:
        processed += len(chunk.faces)
        target = processed * DISPLAY_FACE_BUDGET // chunks.face_count
        allowance = target - assigned
        assigned = target
        if allowance == 0:
            continue
        part = _reduced_chunk(chunk, allowance)
        vertices.append(part.vertices)
        faces.append(part.faces + offset)
        offset += len(part.vertices)
    if faces:
        yield MeshChunk(np.concatenate(vertices), np.concatenate(faces))


def _reduced_chunk(chunk, face_budget):
    if face_budget <= 0:
        return MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    if len(chunk.faces) <= face_budget:
        return chunk
    data = vtk.vtkPolyData()
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(chunk.vertices, deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(TRIANGLE_WIDTH, numpy_to_vtk(chunk.faces.ravel().astype(np.int64), deep=True, array_type=vtk.VTK_ID_TYPE))
    data.SetPoints(points)
    data.SetPolys(cells)
    reducer = vtk.vtkQuadricDecimation()
    reducer.SetInputData(data)
    reducer.SetTargetReduction(max(0.0, 1.0 - face_budget / len(chunk.faces)))
    reducer.Update()
    output = reducer.GetOutput()
    if output.GetNumberOfCells() == 0:
        return MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    vertices = vtk_to_numpy(output.GetPoints().GetData()).copy()
    faces = vtk_to_numpy(output.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(np.int32)
    return MeshChunk(vertices, faces[:face_budget])
