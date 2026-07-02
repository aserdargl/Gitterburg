"""Memory-bounded *streamed* model generation.

The default generator materialises the whole N³ volume (six coordinate arrays
plus the scalar/signed fields) at once, so peak RAM grows with the cube of the
resolution.  This module evaluates the volume one z-slab at a time and only
ever keeps a single thin slab plus the accumulating *surface* mesh (which is
~N²), so peak RAM is dominated by one slab regardless of total resolution.

v1 scope (everything else falls back to the full pipeline — see
:func:`streaming_supported`): uniform grid, plain lattice/TPMS/Auxetic field,
density-control thickness, no sandwich / boundary layers / wall layers /
imported geometry / twist.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

import numpy as np

from core.analysis import MeshStats, extract_solid_mesh_region, weld_vertices
from core.grid import _coerce_cell_size, _meshgrid_from_axes, get_boundary, uniform_axes_mm, uniform_point_counts
from services.cad_region_mapping import preserved_geometry_shell_field
from services.fdm_layer_quantizer import quantize_vertices_to_fdm_layers
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.negative_geometry_field import complement_signed_field
from services.model_evaluation_grid import build_evaluation_grid
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field
from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import ModelGrid
from services.model_lattice_evaluator import resolve_lattice_evaluator
from services.model_threshold_description import density_threshold_description
from services.model_result_assembler import ModelAssemblyInput, assemble_generated_model
from services.model_physical_thickness import physical_thickness_for_threshold, threshold_for_physical_thickness
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_MM_KEY,
    CENTER_GAP_THRESHOLD_KEY,
    FIELD_THICKNESS_KEY,
    PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY,
    PHYSICAL_THICKNESS_PROFILE_KEY,
)
from services.model_service_constants import THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from services.model_service_fields import _raise_if_cancelled

# Modes whose scalar field is a pure per-voxel function and therefore safe to
# evaluate slab-by-slab without global context.
_STREAMABLE_MODES = {"Normal", "TPMS", "Auxetic", "Lattice", "Wall Layers"}

# Approximate sample budget for the global density-threshold pass.
_THRESHOLD_SAMPLE_BUDGET = 5_000_000

# Returned field-view ceiling: above this many voxels the full field is too big
# to return, so it is decimated to a coarse grid (keeps the result bounded).
_FIELD_VIEW_VOXEL_CEILING = 64_000_000  # ~256 MB float32


@dataclass(frozen=True)
class _SlabPlan:
    cell_size: np.ndarray
    dims: np.ndarray
    point_counts: np.ndarray
    lengths: list[float]
    x_mm: np.ndarray
    y_mm: np.ndarray
    z_mm: np.ndarray
    cuts: list[int]
    view_stride: int


def streaming_supported(mode: str, values: dict[str, Any]) -> bool:
    """Return True when *mode*/*values* are handled by the streamed engine."""
    if mode not in _STREAMABLE_MODES:
        return False
    if values.get("custom_enabled"):
        return False
    for blocker in (
        "sandwich_enabled",
        "wall_layers_enabled",
        "boundary_layers_enabled",
        "twist_enabled",
        "twist_after_generated",
    ):
        if values.get(blocker):
            return False
    if values.get("imported_geometry") is not None:
        return False
    control_mode = str(values.get(THICKNESS_CONTROL_MODE_KEY, "density"))
    if control_mode == THICKNESS_CONTROL_MODE:
        return mode == "Wall Layers" and FIELD_THICKNESS_KEY in values
    return "density" in values


def generate_model_streamed(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    resolution: Any,
    cancel_check: Any | None,
    is_preview: bool,
    *,
    slab_target_voxels: int = 8_000_000,
) -> Any:
    """Generate a model slab-by-slab.  Caller must ensure ``streaming_supported``."""
    t_total = perf_counter()
    plan = _build_plan(values, context, resolution, slab_target_voxels)
    lattice_family = str(values.get("lattice_family", "tpms"))
    lattice_eval = resolve_lattice_evaluator(lattice_family)

    density_pct = float(values.get("density", 0.0) or 0.0)
    threshold = _streamed_outer_threshold(
        mode, values, lattice_family, lattice_eval, context, plan, density_pct, cancel_check
    )
    physical_thickness = _streamed_outer_thickness(
        mode, values, lattice_family, lattice_eval, context, plan, threshold
    )
    gap_threshold = _streamed_gap_threshold(values, threshold, physical_thickness)
    if gap_threshold is not None:
        values[CENTER_GAP_THRESHOLD_KEY] = gap_threshold

    mesh = _stream_mesh(mode, values, lattice_family, lattice_eval, context, plan, threshold, gap_threshold, cancel_check)
    timings = {
        "total": perf_counter() - t_total,
        "field_backend": "cpu-streamed",
        PHYSICAL_THICKNESS_PROFILE_KEY: physical_thickness,
        PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY: True,
    }

    return assemble_generated_model(ModelAssemblyInput(
        mode=mode,
        values=values,
        vertices=mesh.vertices,
        faces=mesh.faces,
        stats=mesh.stats,
        thickness_field=float(threshold),
        visualization_field=mesh.field_view,
        visualization_label="Density Gradient",
        description=_streamed_description(values, density_pct, threshold, lattice_family),
        timings=timings,
        sandwich_enabled=False,
        sandwich_thickness=0.0,
        sandwich_panel_visual_scalar=None,
        wall_layer_parts=None,
        mesh_points=resolution.mesh_points,
        mesh_spacing_mm=resolution.mesh_spacing_mm,
        dims=plan.dims,
        point_counts=plan.point_counts,
        point_budget=resolution.point_budget,
        real_x=plan.x_mm,
        real_y=plan.y_mm,
        real_z=plan.z_mm,
        field_values=mesh.field_view,
    ))


def _streamed_outer_threshold(
    mode: str, values: dict[str, Any], family: str, evaluator: Any,
    context: ModelGenerationContext, plan: _SlabPlan, density: float, cancel_check: Any,
) -> float:
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE:
        return _global_density_threshold(mode, values, family, evaluator, context, plan, density, cancel_check)
    center = max((len(plan.cuts) - 2) // 2, 0)
    grid = _slab_model_grid(plan, context, plan.cuts[center], plan.cuts[center + 1])
    field = _slab_field(mode, values, family, evaluator, context, grid)
    target = float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0)
    return threshold_for_physical_thickness(field, grid.mask, grid.real_x, grid.real_y, grid.real_z, target)


def _streamed_outer_thickness(
    mode: str, values: dict[str, Any], family: str, evaluator: Any,
    context: ModelGenerationContext, plan: _SlabPlan, threshold: float,
) -> float:
    center = max((len(plan.cuts) - 2) // 2, 0)
    grid = _slab_model_grid(plan, context, plan.cuts[center], plan.cuts[center + 1])
    field = _slab_field(mode, values, family, evaluator, context, grid)
    return physical_thickness_for_threshold(
        field, grid.mask, grid.real_x, grid.real_y, grid.real_z, threshold
    )


def _streamed_gap_threshold(values: dict[str, Any], threshold: float, thickness: float) -> float | None:
    if not values.get(CENTER_GAP_ENABLED_KEY):
        return None
    gap = max(float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0), 0.0)
    if gap >= thickness:
        raise ValueError(f"Gap ({gap:.3g} mm) must be smaller than TPMS thickness ({thickness:.3g} mm).")
    return threshold * gap / max(thickness, 1e-9)


def _streamed_description(values: dict[str, Any], density: float, threshold: float, family: str) -> str:
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        base = f"thickness~{float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0):.3g} mm"
    else:
        base = density_threshold_description(density, threshold, family)
    gap = float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0)
    return f"{base} | centered gap={gap:.3g} mm" if values.get(CENTER_GAP_ENABLED_KEY) else base


@dataclass(frozen=True)
class _MeshAccumulation:
    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    field_view: np.ndarray


def _build_plan(values: dict[str, Any], context: ModelGenerationContext, resolution: Any, slab_target_voxels: int) -> _SlabPlan:
    cell_size = _coerce_cell_size(values["cell"])
    grid_lengths = context.grid_lengths
    dims = np.array([length / cell_size[i] for i, length in enumerate(grid_lengths)], dtype=float)
    # No max_total_points cap: resolution is bounded by slabbing, not clamped.
    point_counts = uniform_point_counts(cell_size, dims, resolution.mesh_points, resolution.mesh_spacing_mm, None)
    x_mm, y_mm, z_mm = uniform_axes_mm(cell_size, dims, point_counts)

    nx, ny, nz = (int(point_counts[0]), int(point_counts[1]), int(point_counts[2]))
    planes_per_slab = max(2, int(slab_target_voxels // max(nx * ny, 1)))
    cuts = _slab_cuts(nz, planes_per_slab)
    total_voxels = nx * ny * nz
    view_stride = 1 if total_voxels <= _FIELD_VIEW_VOXEL_CEILING else int(np.ceil((total_voxels / _FIELD_VIEW_VOXEL_CEILING) ** (1.0 / 3.0)))
    return _SlabPlan(cell_size, dims, point_counts, list(context.lengths), x_mm, y_mm, z_mm, cuts, view_stride)


def _slab_cuts(nz: int, planes_per_slab: int) -> list[int]:
    """Return shared-plane cut indices: slab i spans planes [cuts[i], cuts[i+1]]."""
    if nz <= planes_per_slab:
        return [0, nz - 1]
    cuts = list(range(0, nz - 1, planes_per_slab - 1))
    if cuts[-1] != nz - 1:
        cuts.append(nz - 1)
    return cuts


def _slab_model_grid(plan: _SlabPlan, context: ModelGenerationContext, z0: int, z1: int) -> ModelGrid:
    """Build a ModelGrid for global z-plane range [z0, z1] (inclusive)."""
    z_slice = plan.z_mm[z0 : z1 + 1]
    x_grid, y_grid, z_grid, real_x, real_y, real_z = _meshgrid_from_axes(plan.cell_size, plan.x_mm, plan.y_mm, z_slice)
    boundary_field = get_boundary(real_x, real_y, real_z, np.array(plan.lengths, dtype=float), context.boundary_type, context.radius_value)
    mask = boundary_field <= 0
    return ModelGrid(x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, plan.point_counts, cell_size=plan.cell_size, dims=plan.dims)


def _slab_field(mode: str, values: dict[str, Any], lattice_family: str, lattice_eval: Any, context: ModelGenerationContext, grid: ModelGrid) -> np.ndarray:
    evaluation_grid = build_evaluation_grid(values, context, grid, _no_twist)
    result = evaluate_model_field(FieldEvaluationInput(
        mode=mode,
        values=values,
        lattice_family=lattice_family,
        lattice_eval=lattice_eval,
        eval_x_grid=evaluation_grid.eval_x_grid,
        eval_y_grid=evaluation_grid.eval_y_grid,
        eval_z_grid=evaluation_grid.eval_z_grid,
        eval_real_x=evaluation_grid.eval_real_x,
        eval_real_y=evaluation_grid.eval_real_y,
        eval_real_z=evaluation_grid.eval_real_z,
        real_x=grid.real_x,
        real_y=grid.real_y,
        real_z=grid.real_z,
        lengths=list(context.lengths),
        mask=grid.mask,
    ))
    return np.asarray(result.field_values, dtype=np.float32)


def _no_twist(*_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover - unreachable (twist unsupported)
    raise RuntimeError("twist is not supported by the streamed pipeline")


def _global_density_threshold(mode, values, lattice_family, lattice_eval, context, plan, density_pct, cancel_check) -> float:
    """Approximate the global |field| percentile threshold from sampled slabs."""
    if density_pct <= 0 or density_pct >= 100:
        raise ValueError("Relative density must be between 0 and 100.")
    samples: list[np.ndarray] = []
    per_slab_budget = max(1, _THRESHOLD_SAMPLE_BUDGET // max(len(plan.cuts) - 1, 1))
    for z0, z1 in zip(plan.cuts[:-1], plan.cuts[1:]):
        _raise_if_cancelled(cancel_check)
        grid = _slab_model_grid(plan, context, z0, z1)
        field = _slab_field(mode, values, lattice_family, lattice_eval, context, grid)
        valid = np.abs(field[grid.mask])
        if valid.size == 0:
            continue
        stride = max(1, valid.size // per_slab_budget)
        samples.append(valid[::stride].astype(np.float32, copy=False))
    if not samples:
        raise ValueError("Boundary mask contains no valid voxels.")
    pooled = np.concatenate(samples)
    target_index = min(max(int(np.ceil((density_pct / 100.0) * pooled.size)) - 1, 0), pooled.size - 1)
    return float(np.partition(pooled, target_index)[target_index])


def _stream_mesh(mode, values, lattice_family, lattice_eval, context, plan, threshold, gap_threshold, cancel_check) -> _MeshAccumulation:
    vert_chunks: list[np.ndarray] = []
    face_chunks: list[np.ndarray] = []
    vert_offset = 0
    solid_count = 0
    total_valid = 0
    surface_area = 0.0
    field_view = _empty_field_view(plan)

    cuts = plan.cuts
    last_index = len(cuts) - 2
    for slab_index, (z0, z1) in enumerate(zip(cuts[:-1], cuts[1:])):
        _raise_if_cancelled(cancel_check)
        grid = _slab_model_grid(plan, context, z0, z1)
        field = _slab_field(mode, values, lattice_family, lattice_eval, context, grid)

        signed = _signed_field(field, threshold, gap_threshold, grid, values)
        verts, faces = extract_solid_mesh_region(
            signed, grid.real_x, grid.real_y, grid.real_z,
            seal_zmin=(slab_index == 0),
            seal_zmax=(slab_index == last_index),
        )
        if len(verts):
            vert_chunks.append(verts)
            face_chunks.append(faces + vert_offset)
            vert_offset += len(verts)

        is_last = slab_index == last_index
        owned = slice(0, field.shape[2] if is_last else field.shape[2] - 1)
        owned_mask = grid.mask[:, :, owned]
        owned_absolute = np.abs(field[:, :, owned])
        owned_solid = (owned_absolute <= threshold) & owned_mask
        if gap_threshold is not None:
            owned_solid &= owned_absolute >= gap_threshold
        if values.get(NEGATIVE_GEOMETRY_KEY):
            owned_solid = owned_mask & ~owned_solid
        solid_count += int(np.count_nonzero(owned_solid))
        total_valid += int(np.count_nonzero(owned_mask))
        _accumulate_field_view(field_view, field, plan, z0, z1, is_last)

    vertices = np.concatenate(vert_chunks) if vert_chunks else np.empty((0, 3), dtype=np.float32)
    faces = np.concatenate(face_chunks) if face_chunks else np.empty((0, 3), dtype=np.int32)
    vertices, faces = weld_vertices(vertices, faces)
    vertices = quantize_vertices_to_fdm_layers(vertices, values)
    if len(faces):
        surface_area = _surface_area(vertices, faces)

    stats = _stats(solid_count, total_valid, surface_area, plan)
    return _MeshAccumulation(vertices, faces, stats, field_view)


def _signed_field(field: np.ndarray, threshold: float, gap_threshold: float | None, grid: ModelGrid, values: dict[str, Any]) -> np.ndarray:
    signed = np.abs(field).astype(np.float32, copy=True)
    signed -= np.float32(threshold)
    if gap_threshold is not None:
        np.maximum(signed, np.float32(gap_threshold) - np.abs(field), out=signed)
    np.maximum(signed, grid.boundary_field, out=signed)
    shell = preserved_geometry_shell_field(values, grid.boundary_field)
    if shell is not None:
        np.minimum(signed, shell, out=signed)
    if values.get(NEGATIVE_GEOMETRY_KEY):
        return complement_signed_field(signed, grid.boundary_field)
    return signed


def _empty_field_view(plan: _SlabPlan) -> np.ndarray:
    s = plan.view_stride
    shape = (len(plan.x_mm[::s]), len(plan.y_mm[::s]), len(plan.z_mm[::s]))
    return np.empty(shape, dtype=np.float32)


def _accumulate_field_view(field_view: np.ndarray, field: np.ndarray, plan: _SlabPlan, z0: int, z1: int, is_last: bool) -> None:
    s = plan.view_stride
    z_hi = z1 + 1 if is_last else z1  # owned global planes
    global_planes = np.arange(z0, z_hi)
    keep = global_planes[global_planes % s == 0]
    if keep.size == 0:
        return
    local = keep - z0
    out_z = keep // s
    field_view[:, :, out_z] = field[::s, ::s, :][:, :, local]


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(a, b)
    return float(np.sum(0.5 * np.sqrt(np.sum(cross.astype(np.float64) ** 2, axis=1))))


def _stats(solid_count: int, total_valid: int, surface_area: float, plan: _SlabPlan) -> MeshStats:
    porosity = 1.0 - (solid_count / total_valid) if total_valid else 1.0
    relative_density = 1.0 - porosity
    cs = plan.cell_size
    voxel_volume = (
        (cs[0] * plan.dims[0] / plan.point_counts[0])
        * (cs[1] * plan.dims[1] / plan.point_counts[1])
        * (cs[2] * plan.dims[2] / plan.point_counts[2])
    )
    return MeshStats(
        relative_density=relative_density,
        porosity=porosity,
        solid_volume=solid_count * voxel_volume,
        surface_area=surface_area,
    )
