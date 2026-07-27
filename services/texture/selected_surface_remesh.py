"""Selected Texture Studio surface remeshing."""

from __future__ import annotations


def remesh_selected_surface(mesh, selected_face_indices: set[int], target_size_mm: float):
    """Adaptively subdivide only selected triangles to the requested edge size."""
    if not selected_face_indices:
        return mesh.copy(), set()
    selected = mesh.extract_cells(sorted(selected_face_indices)).extract_surface(algorithm="dataset_surface").triangulate()
    remeshed = selected.subdivide_adaptive(max_edge_len=float(target_size_mm), max_n_passes=8)
    remaining_ids = [i for i in range(mesh.n_cells) if i not in selected_face_indices]
    if not remaining_ids:
        return remeshed, set(range(remeshed.n_cells))
    remaining = mesh.extract_cells(remaining_ids).extract_surface(algorithm="dataset_surface")
    combined = remeshed.merge(remaining, merge_points=False)
    return combined, set(range(remeshed.n_cells))
