"""Apply the RustMech volume kernels to an arbitrary closed boundary in mm."""

from dataclasses import replace
from math import prod

import numpy as np
import pyvista as pv

from .imported_geometry import validate_solid_surface
from .mesh_resources import require_memory
from .model import FEMesh, MESH_TYPES, MeshSettings, TETRAHEDRAL_MESH_TYPES
from .rust_mesh import build_hex_grid, select_voxels
from .tetrahedral_mesh import generate_tetrahedral_mesh


def mesh_closed_surface(
    surface: pv.PolyData, settings: MeshSettings, *, chunked=False, on_progress=None
) -> FEMesh:
    """Generate a fitted TET mesh or a voxel HEX mesh in the source coordinates."""
    tetra = settings.mesh_type in TETRAHEDRAL_MESH_TYPES
    if settings.mesh_type not in MESH_TYPES:
        raise ValueError("Unsupported volume element type.")
    h = settings.mesh_resolution
    if not np.isfinite(h) or h <= 0:
        raise ValueError("Global mesh size must be positive and finite.")
    if tetra and (not np.isfinite(settings.local_mesh_size) or not 0 < settings.local_mesh_size <= h):
        raise ValueError("Local mesh size must be positive and at most the global size.")
    if tetra and settings.tetra_strategy not in ("auto", "netgen"):
        raise ValueError("Periodic tetrahedra require a RustMech-generated repeating specimen.")
    boundary = surface.triangulate().clean()
    if not boundary.n_cells or not np.isfinite(boundary.points).all():
        raise ValueError("Choose a closed surface with finite coordinates.")
    validate_solid_surface(boundary, require_single=False)
    bounds = np.asarray(boundary.bounds).reshape(3, 2)
    origin, extent = bounds[:, 0], np.diff(bounds, axis=1).ravel()
    if np.any(extent <= 0):
        raise ValueError("A volume mesh requires positive extent on all three axes.")
    boundary.points = np.asarray(boundary.points, dtype=np.float64) - origin
    if tetra:
        reference_step = settings.stl_resolution or min(h, settings.local_mesh_size)
        mesh = generate_tetrahedral_mesh(
            replace(settings, size=float(extent[2]), stl_resolution=reference_step, tetra_strategy="netgen"),
            boundary, external_boundary=True, on_progress=on_progress,
        )
    else:
        mesh = _voxel_mesh(boundary, extent, h, settings.mesh_type == "HEX20", chunked, on_progress)
    mesh.grid.points += origin
    if mesh.removed_grid.n_points:
        mesh.removed_grid.points += origin
    return mesh


def _voxel_mesh(boundary, extent, h, quadratic, chunked, on_progress):
    dimensions = tuple(max(1, int(np.ceil(width / h))) for width in extent)
    count = prod(dimensions)
    if count > np.iinfo(np.uint32).max:
        raise ValueError("Voxel grid exceeds the Rust index limit. Increase the global mesh size.")
    spacing = extent / dimensions
    batch = min(count, 250_000) if chunked else count
    require_memory(count * 8 + batch * 100, "Surface voxel sampling")
    axes = [(np.arange(n) + 0.5) * step for n, step in zip(dimensions, spacing)]
    values = np.empty(count, dtype=np.float64)
    for start in range(0, count, batch):
        stop = min(count, start + batch)
        if on_progress:
            on_progress(f"Sampling voxel centres: {stop:,} / {count:,}")
        indices = np.unravel_index(np.arange(start, stop), dimensions)
        points = np.column_stack([axis[index] for axis, index in zip(axes, indices)])
        inside = pv.PolyData(points).select_interior_points(boundary, method="cell_locator", check_surface=False)
        values[start:stop] = np.logical_not(inside.point_data["selected_points"])
    candidates = int(np.count_nonzero(values == 0))
    if not candidates:
        raise ValueError("No solid voxel centres found. Reduce the global mesh size or use tetrahedra.")
    retained, removed, components = select_voxels(values.reshape(dimensions), candidates)
    del values
    if on_progress:
        on_progress("Assembling hexahedral elements")
    grid, bottom, top = build_hex_grid(retained, 1.0, quadratic=quadratic, return_boundaries=True)
    discarded = build_hex_grid(removed, 1.0, quadratic=quadratic)
    grid.points *= spacing
    if discarded.n_points:
        discarded.points *= spacing
    grid.field_data["meshing_method"] = ["Rust voxel"]
    return FEMesh(
        grid, float(spacing.max()), None, 100 * grid.n_cells / count, 1,
        bottom, top, discarded, components, candidates,
    )
