"""Build a coherent viewport surface from bounded global field samples."""

from math import prod

import numpy as np

from core.analysis import extract_partitioned_solid_mesh
from core.tpms_surface_mesh import extract_tpms_surface_mesh
from services.mesh_chunk import MeshChunk

PREVIEW_POINT_BUDGET = 250_000


def build_surface_preview(signed, boundary, plan, zero_surface):
    """Contour one sampled global field so display blocks have no cracks."""
    stride = _sample_stride(signed.shape)
    selection = (slice(None, None, stride),) * 3
    coordinates = np.meshgrid(*(axis[::plan.view_stride][::stride] for axis in (
        plan.x_mm, plan.y_mm, plan.z_mm,
    )), indexing="ij")
    if zero_surface:
        vertices, faces = extract_tpms_surface_mesh(signed[selection], boundary[selection], *coordinates)
    else:
        vertices, faces = extract_partitioned_solid_mesh(signed[selection], *coordinates, worker_count=1)
    return MeshChunk(vertices, faces)


def _sample_stride(shape):
    low, high = 1, max(shape)
    while low < high:
        middle = (low + high) // 2
        if prod((n + middle - 1) // middle for n in shape) > PREVIEW_POINT_BUDGET:
            low = middle + 1
        else:
            high = middle
    return low
