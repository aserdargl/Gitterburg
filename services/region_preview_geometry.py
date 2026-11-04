"""Detached array preparation for Region Designer preview geometry."""
def prepare_region_preview(vertices, faces, overlay, section):
    """Partition and slice independent geometry without creating actors."""
    if faces.size == 0:
        return []
    groups = []
    if isinstance(overlay, dict) and overlay.get("mode") == "regions":
        groups = [(index, faces[int(region.get("start", 0)):int(region.get("end", 0))])
                  for index, region in enumerate(overlay.get("regions", []))]
    elif isinstance(overlay, dict) and overlay.get("mode") == "region_merge":
        axis = {"X": 0, "Y": 1, "Z": 2}.get(str(overlay.get("axis", "X")).upper(), 0)
        boundaries = [float(value) for value in overlay.get("boundaries", [])]
        centers = vertices[faces].mean(axis=1)[:, axis]
        low = float("-inf")
        for index, high in enumerate([*boundaries, float("inf")]):
            mask = (centers >= low) & (centers <= high if index == len(boundaries) else centers < high)
            groups.append((index, faces[mask]))
            low = high
    prepared = []
    for index, region_faces in groups:
        points, cells = section_preview_geometry(vertices, region_faces, *section)
        if len(cells):
            prepared.append((index, points, cells))
    if not prepared:
        points, cells = section_preview_geometry(vertices, faces, *section)
        if len(cells):
            prepared.append((0, points, cells))
    return prepared


def section_preview_geometry(vertices, faces, enabled, axis, position):
    if not enabled or faces.size == 0:
        return vertices, faces
    try:
        import numpy as np
        import pyvista as pv

        axis_index = {"X": 0, "Y": 1, "Z": 2}.get(axis, 2)
        mins = np.min(vertices, axis=0)
        maxs = np.max(vertices, axis=0)
        center = (mins + maxs) * 0.5
        half_span = max(float(maxs[axis_index] - mins[axis_index]) * 0.5, 1e-6)
        origin = center.astype(float)
        origin[axis_index] = float(center[axis_index] + half_span * (position / 100.0))
        normal = [0.0, 0.0, 0.0]
        normal[axis_index] = 1.0
        pv_faces = np.column_stack([np.full(len(faces), 3, dtype=np.int32), faces.astype(np.int32)]).ravel()
        sliced = pv.PolyData(np.asarray(vertices, dtype=np.float32), pv_faces).slice(
            normal=normal,
            origin=tuple(float(value) for value in origin),
            generate_triangles=True,
        ).triangulate()
        if sliced.n_cells == 0 or sliced.n_points == 0:
            return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
        sliced = sliced.clean()
        if sliced.n_cells == 0 or sliced.n_points == 0:
            return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
        sliced_faces = np.asarray(sliced.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
        return np.asarray(sliced.points, dtype=np.float32), sliced_faces
    except Exception:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

