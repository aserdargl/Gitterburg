"""Measured worker policy for exact VTK surface extraction."""

from __future__ import annotations

from core.mesh_extraction_constants import (
    EXPERIMENTAL_SURFACE_MAX_WORKERS,
    PARALLEL_SURFACE_MIN_SLAB_CELLS,
    SURFACE_MESH_SINGLE_STRATEGY,
    SURFACE_MESH_SLAB_STRATEGY,
    SURFACE_MESH_STRATEGY_PROFILE_KEY,
    SURFACE_MESH_WORKERS_PROFILE_KEY,
    VTK_SMP_BACKEND_PROFILE_KEY,
)


def surface_worker_count(z_cells: int, requested_workers: int | None = None) -> int:
    """Return the exact extraction worker count selected by current evidence."""
    if requested_workers is None:
        return 1
    if z_cells < PARALLEL_SURFACE_MIN_SLAB_CELLS * 2:
        return 1
    size_limit = max(z_cells // PARALLEL_SURFACE_MIN_SLAB_CELLS, 1)
    return max(1, min(int(requested_workers), size_limit, EXPERIMENTAL_SURFACE_MAX_WORKERS))


def surface_extraction_profile(
    z_points: int,
    requested_workers: int | None = None,
) -> dict[str, int | str]:
    """Return scalar diagnostics written to generation performance logs."""
    workers = surface_worker_count(max(int(z_points) - 1, 0), requested_workers)
    strategy = SURFACE_MESH_SINGLE_STRATEGY if workers == 1 else SURFACE_MESH_SLAB_STRATEGY
    return {
        SURFACE_MESH_WORKERS_PROFILE_KEY: workers,
        SURFACE_MESH_STRATEGY_PROFILE_KEY: strategy,
        VTK_SMP_BACKEND_PROFILE_KEY: vtk_smp_backend(),
    }


def vtk_smp_backend() -> str:
    """Return the active VTK SMP backend name without affecting extraction."""
    try:
        import vtk

        return str(vtk.vtkSMPTools.GetBackend())
    except Exception:
        return "Unavailable"

