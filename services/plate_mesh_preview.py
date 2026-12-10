"""Prepare a bounded draw mesh from a printable specimen's real triangles."""

from dataclasses import dataclass, replace
from math import sqrt

import numpy as np

from services.task_cancellation import raise_if_task_cancelled


PLATE_PREVIEW_FACE_LIMIT = 12000
PLATE_MOTION_FACE_LIMITS = (1800, 500, 150)


@dataclass(frozen=True)
class PlatePreviewMesh:
    vertices: np.ndarray
    faces: np.ndarray
    normals: np.ndarray
    motion_levels: tuple["PlatePreviewMesh", ...] = ()

    def translated(self, offset):
        return replace(self, vertices=self.vertices + offset,
                       motion_levels=tuple(level.translated(offset) for level in self.motion_levels))


def build_plate_preview(specimen, cancel_check=None, *, face_limit=PLATE_PREVIEW_FACE_LIMIT, motion=True):
    """Use exact small meshes and surface simplification for dense or disk-backed models."""
    vertices, faces, offset = [], [], 0
    total = 0
    for chunk in specimen.parts():
        raise_if_task_cancelled(cancel_check)
        if not len(chunk.faces):
            continue
        total += len(chunk.faces)
        if total > face_limit:
            points, triangles = _simplify_surface(specimen, cancel_check, face_limit)
            break
        indices, compact = np.unique(chunk.faces, return_inverse=True)
        vertices.append(np.asarray(chunk.vertices[indices], dtype=np.float64))
        faces.append(compact.reshape(-1, 3).astype(np.int32) + offset)
        offset += len(vertices[-1])
    else:
        points, triangles = np.concatenate(vertices), np.concatenate(faces)
    points = np.ascontiguousarray(np.clip(points - specimen.lower, 0, specimen.size), dtype=np.float32)
    preview = _preview_mesh(points, triangles)
    if motion and len(preview.faces) > PLATE_MOTION_FACE_LIMITS[-1]:
        preview = replace(preview, motion_levels=_motion_levels(preview, cancel_check))
    return preview


def _preview_mesh(points, triangles):
    corners = points[triangles]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    valid = np.isfinite(lengths) & (lengths > 0)
    return PlatePreviewMesh(points, triangles[valid], normals[valid] / lengths[valid, None])


def _motion_levels(preview, cancel_check):
    import pyvista as pv
    from vtkmodules.vtkFiltersCore import vtkQuadricDecimation

    surface = pv.PolyData.from_regular_faces(preview.vertices, preview.faces)
    levels = []
    for limit in PLATE_MOTION_FACE_LIMITS:
        if surface.GetNumberOfPolys() <= limit:
            continue
        raise_if_task_cancelled(cancel_check)
        decimate = vtkQuadricDecimation()
        decimate.SetInputData(surface)
        decimate.SetTargetReduction(1 - limit / surface.GetNumberOfPolys())
        decimate.VolumePreservationOn()
        decimate.Update()
        result = decimate.GetOutput()
        if not 0 < result.GetNumberOfPolys() < surface.GetNumberOfPolys():
            continue
        surface = pv.wrap(result)
        levels.append(_preview_mesh(np.array(surface.points, dtype=np.float32, copy=True),
                                    np.array(surface.regular_faces, dtype=np.int32, copy=True)))
    return tuple(level for level in levels if len(level.faces))


def _simplify_surface(specimen, cancel_check, face_limit):
    import pyvista as pv
    from vtkmodules.vtkFiltersCore import vtkAppendPolyData, vtkQuadricClustering, vtkQuadricDecimation

    from services.bounded_mesh_display import sampled_progress_chunk

    chunks = getattr(specimen.source, "mesh_chunks", ()) if specimen.is_model else ()
    chunk_count = max(1, len(chunks))
    resolution = max(4, round(80 * sqrt(face_limit / PLATE_PREVIEW_FACE_LIMIT) / (chunk_count ** (1 / 3))))
    largest_input = max(face_limit * 8 // chunk_count, 160)
    append = vtkAppendPolyData()
    fallback = None
    for chunk in specimen.parts():
        raise_if_task_cancelled(cancel_check)
        if not len(chunk.faces):
            continue
        mesh = pv.PolyData.from_regular_faces(chunk.vertices, chunk.faces)
        if fallback is None:
            fallback = sampled_progress_chunk(chunk, face_limit)
        if len(chunk.faces) > largest_input:
            bounds = mesh.GetBounds()
            size = np.subtract(bounds[1::2], bounds[::2])
            divisions = np.maximum(3, np.ceil(resolution * size / max(size.max(), 1e-9))).astype(int)
            cluster = vtkQuadricClustering()
            cluster.SetNumberOfDivisions(*divisions.tolist())
            cluster.SetInputData(mesh)
            cluster.Update()
            mesh = cluster.GetOutput()
        append.AddInputData(mesh)
    append.Update()
    raise_if_task_cancelled(cancel_check)
    surface = append.GetOutput()
    if surface.GetNumberOfPolys() > face_limit:
        decimate = vtkQuadricDecimation()
        decimate.SetInputData(surface)
        decimate.SetTargetReduction(1 - face_limit / surface.GetNumberOfPolys())
        decimate.VolumePreservationOn()
        decimate.Update()
        surface = decimate.GetOutput()
    raise_if_task_cancelled(cancel_check)
    if not surface.GetNumberOfPolys():
        return fallback.vertices, fallback.faces
    mesh = pv.wrap(surface)
    return np.array(mesh.points, copy=True), np.asarray(mesh.regular_faces, dtype=np.int32).copy()


def build_reduced_plate_layers(specimen, percent):
    """Reduce only the draw meshes, keeping body and support colors separate."""
    from services.conical_supports import editable_supports, support_source

    def reduced(part):
        total = sum(len(chunk.faces) for chunk in part.parts())
        return build_plate_preview(part, face_limit=max(4, min(total, PLATE_PREVIEW_FACE_LIMIT) * percent // 100),
                                   motion=False)

    placement = editable_supports(specimen.source) if specimen.is_model else None
    if placement is None or placement.mesh is None:
        return reduced(specimen), None
    source = replace(specimen, source=support_source(specimen.source), lower=tuple(placement.low),
                     size=tuple(placement.high - placement.low))
    body = reduced(source)
    body = body.translated(placement.low + placement.shift - specimen.lower)
    supports = replace(specimen, source=placement.mesh, is_model=False)
    return body, reduced(supports)
