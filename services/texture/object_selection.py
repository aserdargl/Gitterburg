"""Connected-object discovery for Texture Studio selection."""

from __future__ import annotations

import numpy as np

from services.texture.selection_constants import OBJECT_COMPONENT_CELL_ID_ARRAY


def connected_object_faces(mesh, seed_cell_id: int) -> set[int]:
    """Return source cell ids belonging to the clicked connected object."""
    if seed_cell_id < 0 or seed_cell_id >= int(mesh.n_cells):
        return set()
    connected = _connected_mesh_with_source_ids(mesh)
    source_ids = np.asarray(connected.cell_data[OBJECT_COMPONENT_CELL_ID_ARRAY], dtype=np.int64)
    region_ids = np.asarray(connected.cell_data["RegionId"], dtype=np.int64)
    matches = np.flatnonzero(source_ids == seed_cell_id)
    if matches.size == 0:
        return set()
    region_id = region_ids[int(matches[0])]
    return set(source_ids[region_ids == region_id].tolist())


def _connected_mesh_with_source_ids(mesh):
    """Label connected cells while retaining their source cell ids."""
    source = mesh.copy(deep=False)
    source.cell_data[OBJECT_COMPONENT_CELL_ID_ARRAY] = np.arange(mesh.n_cells, dtype=np.int64)
    return source.connectivity(extraction_mode="all", label_regions=True)

