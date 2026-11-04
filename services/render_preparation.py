"""Prepare owned region geometry without touching a live scene."""
import numpy as np


def prepare_region_surfaces(source, regions):
    """Return detached surfaces using the original extraction/filter order."""
    owned = source.copy(deep=True)
    count = int(owned.n_cells)
    parts = []
    for region in regions:
        start = max(0, min(int(region.get("start", 0)), count))
        end = max(start, min(int(region.get("end", start)), count))
        if end <= start:
            parts.append(None)
            continue
        cells = np.arange(start, end, dtype=np.int64)
        parts.append(owned.extract_cells(cells).extract_surface(algorithm="dataset_surface").triangulate().clean())
    return parts


def prepare_materialized_mesh(model):
    """Materialize a private model shell and construct its display data."""
    import pyvista as pv
    from services.model_mesh_parts import materialize_model_mesh

    vertices, faces = materialize_model_mesh(model)
    mesh = pv.PolyData.from_regular_faces(vertices, faces, deep=False)
    return vertices, faces, mesh


def prepare_wall_layer_surfaces(parts):
    """Build detached layer data using the original triangle connectivity."""
    import pyvista as pv

    result = {}
    for key in ("outer", "core"):
        part = parts.get(key)
        if not part:
            continue
        vertices = np.array(part.get("vertices"), dtype=float, copy=True)
        faces = np.array(part.get("faces"), dtype=np.int32, copy=True)
        if vertices.size and faces.size:
            result[key] = pv.PolyData.from_regular_faces(vertices, faces, deep=False)
    return result
