"""Measure the solid volume represented by an STL-compatible surface."""

import math

import numpy as np


def model_stl_solid_volume(model) -> float | None:
    """Use validated chunk metrics or measure the stored export triangles."""
    from services.model_mesh_parts import iter_model_mesh_parts

    chunks = getattr(model, "mesh_chunks", ())
    face_count = getattr(chunks, "face_count", 0)
    if face_count:
        volume = _validated_chunk_volume(model, face_count)
        if volume is not None:
            return volume

    volumes = []
    for part in iter_model_mesh_parts(model):
        if len(part.faces):
            volume = signed_stl_solid_volume(part.vertices, part.faces)
            if volume is None:
                return None
            volumes.append(volume)
    return abs(math.fsum(volumes)) if volumes else None


def _validated_chunk_volume(model, face_count: int) -> float | None:
    profile = model.profile
    if profile.get("mesh_disk_backed") and face_count == profile.get("triangle_count"):
        topology = profile.get("mesh_topology", {})
        volume = profile.get("mesh_volume")
    elif profile.get("morph_mesh_disk_backed") and face_count == profile.get("morph_triangle_count"):
        topology = profile.get("morph_quality", {})
        volume = model.stats.solid_volume
    else:
        return None

    if topology.get("watertight") and topology.get("winding_consistent") and volume is not None and math.isfinite(volume):
        return abs(float(volume))
    return None


def signed_stl_solid_volume(vertices, faces) -> float | None:
    """Measure a closed, consistently oriented surface at STL coordinate precision."""
    import trimesh

    from core.mesh_vertex_indexing import weld_exact_mesh_vertices
    from services.binary_stl_stream_writer import _valid_normals

    points = np.asarray(vertices, dtype=np.float32)
    triangles = np.asarray(faces, dtype=np.int32)
    if points.ndim != 2 or points.shape[1] != 3 or triangles.ndim != 2 or triangles.shape[1] != 3:
        return None
    if not triangles.size or triangles.min() < 0 or triangles.max() >= len(points) or not np.all(np.isfinite(points)):
        return None
    _, valid = _valid_normals(*(points[triangles[:, corner]] for corner in range(3)))
    triangles = triangles[valid]
    if not triangles.size:
        return None
    points, triangles = weld_exact_mesh_vertices(points, triangles)
    mesh = trimesh.Trimesh(vertices=points, faces=triangles, process=False)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        return None
    volume = float(mesh.volume)
    return volume if math.isfinite(volume) else None
