"""Mesh quality measurements and compression fixture geometry."""

import numpy as np
import pyvista as pv

from .rust_mesh import tet_metrics

PLATEN_MARGIN_RATIO = 0.12
QUALITY_METRICS = ("scaled_jacobian", "max_edge_ratio", "volume")


def mesh_quality(grid: pv.UnstructuredGrid) -> tuple[pv.UnstructuredGrid, dict]:
    cell_type = grid.celltypes[0]
    is_quadratic = cell_type in (pv.CellType.QUADRATIC_TETRA, pv.CellType.QUADRATIC_HEXAHEDRON)
    is_tetrahedral = cell_type in (pv.CellType.TETRA, pv.CellType.QUADRATIC_TETRA)
    linear = grid.linear_copy() if is_quadratic else grid
    if is_tetrahedral:
        measured = linear.cell_quality(["scaled_jacobian", "volume"], null_value=np.nan)
        _, measured.cell_data["max_edge_ratio"] = tet_metrics(grid)
    else:
        measured = linear.cell_quality(list(QUALITY_METRICS), null_value=np.nan)
    quality = grid.copy(deep=False) if is_quadratic else measured
    if is_quadratic:
        quality.cell_data.update(measured.cell_data)
    sj, ratio, volume = (
        np.asarray(quality.cell_data[name]) for name in QUALITY_METRICS
    )
    valid = (
        np.isfinite(sj)
        & np.isfinite(ratio)
        & np.isfinite(volume)
        & (sj > 0)
        & (ratio >= 0.9999999999)
        & (volume > 0)
    )
    quality.cell_data["quality_valid"] = valid.astype(np.uint8)
    report = {
        "nodes": grid.n_points,
        "elements": grid.n_cells,
        "invalid_or_unmeasurable": int(np.count_nonzero(~valid)),
    }
    for name in QUALITY_METRICS:
        values = np.asarray(quality.cell_data[name])
        finite = values[np.isfinite(values)]
        report[name + "_range"] = (
            [float(finite.min()), float(finite.max())] if finite.size else None
        )
    return quality, report


def make_compression_platens(
    size: float, top_displacement_z: float = 0.0, xy_bounds=None
) -> tuple[pv.PolyData, pv.PolyData]:
    """Create bottom floor platen (Z <= 0) and top compression platen (Z >= size + u_z)."""
    margin = PLATEN_MARGIN_RATIO * float(size)
    thickness = max(0.08 * float(size), 0.25)
    x_min, x_max = -margin, float(size) + margin
    y_min, y_max = -margin, float(size) + margin
    if xy_bounds is not None:
        x_min, x_max, y_min, y_max = xy_bounds
        x_min, x_max = x_min-margin, x_max+margin
        y_min, y_max = y_min-margin, y_max+margin
    bottom_platen = (
        pv.Box(bounds=(x_min, x_max, y_min, y_max, -thickness, 0.0))
        .triangulate()
        .compute_normals(auto_orient_normals=True, split_vertices=True)
    )
    z_top_base = float(size) + float(top_displacement_z)
    top_platen = (
        pv.Box(
            bounds=(
                x_min,
                x_max,
                y_min,
                y_max,
                z_top_base,
                z_top_base + thickness,
            )
        )
        .triangulate()
        .compute_normals(auto_orient_normals=True, split_vertices=True)
    )
    return bottom_platen, top_platen
