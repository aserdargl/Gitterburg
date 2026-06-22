from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import numpy as np

from constants import STRUCTURED_INTERPHASE_FINAL_BUDGET, STRUCTURED_INTERPHASE_PREVIEW_BUDGET
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.model_entities import GeneratedModel
from services.region_project_domain import (
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    RegionRecipe,
    TransitionRecipe,
    STRUCTURED_INTERPHASE_FAMILIES,
    STRUCTURED_INTERPHASE_HEAVY_POINTS,
    STRUCTURED_INTERPHASE_MIN_EXTENT_MM,
    STRUCTURED_INTERPHASE_THIN_ASPECT,
)
from services.region_project_interphase_bounds import (
    DEFAULT_AXES_MAP,
    MIN_AXIS_EXTENT,
    contact_interphase_bounds,
    cross_axes,
    interphase_axis_index,
    sized_interphase_bounds,
)
from services.region_project_interphase_runner import run_structured_interphase_worker
from services.region_project_interphase_material import (
    apply_interphase_material_metadata,
    interphase_material_name,
)
from services.region_project_interphase_solid import generate_solid_interphase_model


AUTO_LIGHTEN_FINAL_BUDGET = 80_000
AUTO_LIGHTEN_FINAL_MESH = 12
AUTO_LIGHTEN_MIN_MESH = 8
AUTO_LIGHTEN_PREVIEW_BUDGET = 45_000
AUTO_LIGHTEN_PREVIEW_MESH = 10
INTERPHASE_COLOR = "#F6C85F"
MIN_STRUCTURED_MESH = 10
POROUS_CENTROIDAL_ITERATIONS = 1
POROUS_FINAL_GRID_SIZE = 14
POROUS_FOAM_SIGMA = 1.6
POROUS_PREVIEW_GRID_SIZE = 12
POROUS_RANDOM_SEED = 42
POROUS_SEED_COUNT = 12
POROUS_WEIGHT_SCALE = 0.35
STRUCTURED_INTERPHASE_TITLE = "Interphase"

POROUS_MODE_BY_STRUCTURE = {
    "Voronoi Cell": "Voronoi Cell",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    **{mode: mode for mode in ADVANCED_POROUS_MODES},
}


@dataclass(frozen=True)
class _InterphaseContext:
    index: int
    transition: TransitionRecipe
    left_model: GeneratedModel
    right_model: GeneratedModel
    left_recipe: RegionRecipe
    right_recipe: RegionRecipe
    bounds: np.ndarray
    family: str
    structure: str


@dataclass(frozen=True)
class _StructuredFrame:
    shape: str
    axes_map: tuple[int, int, int]
    extents: np.ndarray
    boundary_type: str
    boundary_radius: float


@dataclass(frozen=True)
class _StructuredMetrics:
    estimated_points: int
    aspect: float
    requested_mesh: int
    requested_budget: int


@dataclass(frozen=True)
class _StructuredSpec:
    mode: str
    values: dict[str, Any]
    mesh: int
    point_budget: int
    lighten_info: dict[str, Any] | None


def generate_contact_interphases(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    *,
    preview: bool = False,
) -> list[dict[str, Any]]:
    """Generate contact interphase models for enabled project transitions."""
    regions_by_name = {region.name: region for region in project.regions}
    items = [_contact_interphase_payload(index, transition, regions_by_name, region_models, preview) for index, transition in enumerate(project.transitions)]
    return [item for item in items if item is not None]


def _contact_interphase_payload(
    index: int,
    transition: TransitionRecipe,
    regions_by_name: dict[str, RegionRecipe],
    region_models: dict[str, GeneratedModel],
    preview: bool,
) -> dict[str, Any] | None:
    context = _interphase_context(index, transition, regions_by_name, region_models)
    if context is None:
        return None
    model, family, structure = _interphase_model(context, preview)
    if model is None or _model_is_empty(model):
        return None
    apply_interphase_material_metadata(model, transition, _interphase_shape(transition))
    return _interphase_payload(context, model, family, structure)


def _interphase_context(
    index: int,
    transition: TransitionRecipe,
    regions_by_name: dict[str, RegionRecipe],
    region_models: dict[str, GeneratedModel],
) -> _InterphaseContext | None:
    thickness = _enabled_thickness(transition)
    sources = _contact_sources(transition, regions_by_name, region_models)
    if thickness is None or sources is None:
        return None
    left_model, right_model, left_recipe, right_recipe = sources
    bounds = _prepared_interphase_bounds(transition, left_model, right_model, thickness)
    if bounds is None:
        return None
    return _context_from_sources(index, transition, sources, bounds)


def _context_from_sources(
    index: int,
    transition: TransitionRecipe,
    sources: tuple[GeneratedModel, GeneratedModel, RegionRecipe, RegionRecipe],
    bounds: np.ndarray,
) -> _InterphaseContext:
    family, structure = _interphase_family_structure(transition)
    left_model, right_model, left_recipe, right_recipe = sources
    return _InterphaseContext(index, transition, left_model, right_model, left_recipe, right_recipe, bounds, family, structure)


def _enabled_thickness(transition: TransitionRecipe) -> float | None:
    if not bool(getattr(transition, "interphase_enabled", False)):
        return None
    thickness = max(float(getattr(transition, "interphase_thickness", 0.0) or 0.0), 0.0)
    return thickness if thickness > 0.0 else None


def _contact_sources(
    transition: TransitionRecipe,
    regions_by_name: dict[str, RegionRecipe],
    region_models: dict[str, GeneratedModel],
) -> tuple[GeneratedModel, GeneratedModel, RegionRecipe, RegionRecipe] | None:
    left_model = region_models.get(transition.left)
    right_model = region_models.get(transition.right)
    left_recipe = regions_by_name.get(transition.left)
    right_recipe = regions_by_name.get(transition.right)
    if left_model is None or right_model is None or left_recipe is None or right_recipe is None:
        return None
    return left_model, right_model, left_recipe, right_recipe


def _prepared_interphase_bounds(
    transition: TransitionRecipe,
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    thickness: float,
) -> np.ndarray | None:
    bounds = contact_interphase_bounds(left_model, right_model, thickness)
    if bounds is None:
        return None
    shape = _interphase_shape(transition)
    size = max(float(getattr(transition, "interphase_size", 0.0) or 0.0), 0.0)
    return sized_interphase_bounds(bounds, shape, size)


def _interphase_family_structure(transition: TransitionRecipe) -> tuple[str, str]:
    family = str(getattr(transition, "interphase_family", "solid") or "solid").lower()
    structure = str(getattr(transition, "interphase_structure", "Solid") or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Solid"))
    return family, structure


def _interphase_model(context: _InterphaseContext, preview: bool) -> tuple[GeneratedModel | None, str, str]:
    if context.family not in STRUCTURED_INTERPHASE_FAMILIES:
        return _solid_interphase_tuple(context, is_fallback=False)
    model = _structured_interphase_model(context, preview)
    if model is not None:
        return model, context.family, context.structure
    return _solid_interphase_tuple(context, is_fallback=True)


def _solid_interphase_tuple(context: _InterphaseContext, *, is_fallback: bool) -> tuple[GeneratedModel, str, str]:
    shape = _interphase_shape(context.transition)
    model = generate_solid_interphase_model(context.bounds, _interphase_title(context.index), shape)
    if is_fallback:
        model.description = f"solid fallback for {context.family}:{context.structure} interphase"
    return model, "solid", "Solid"


def _interphase_payload(
    context: _InterphaseContext,
    model: GeneratedModel,
    family: str,
    structure: str,
) -> dict[str, Any]:
    return {
        **_interphase_identity_payload(context, family, structure),
        "model": model,
        "warning": _interphase_warning_from_model(model),
    }


def _interphase_identity_payload(context: _InterphaseContext, family: str, structure: str) -> dict[str, Any]:
    return {
        "name": _interphase_title(context.index),
        "family": family,
        "structure": structure,
        "color": INTERPHASE_COLOR,
        "shape": _interphase_shape(context.transition),
        "material": interphase_material_name(context.transition),
    }


def _interphase_shape(transition: TransitionRecipe) -> str:
    return _normalize_interphase_shape(getattr(transition, "interphase_shape", "box"))


def _normalize_interphase_shape(value: Any) -> str:
    shape = str(value or "box").strip().lower()
    mapping = _shape_aliases()
    return mapping.get(shape, shape if shape in {"box", "square", "circular"} else "box")


def _shape_aliases() -> dict[str, str]:
    return {
        "rect": "box",
        "rectangle": "box",
        "cuboid": "box",
        "square": "square",
        "karesel": "square",
        "circle": "circular",
        "dairesel": "circular",
        "cylinder": "circular",
        "cylindrical": "circular",
    }


def _structured_interphase_model(context: _InterphaseContext, preview: bool) -> GeneratedModel | None:
    frame = _structured_frame(context)
    if not _structured_interphase_bounds_are_safe(frame.extents):
        return None
    spec = _structured_interphase_spec(context, frame, preview)
    model = run_structured_interphase_worker(spec.mode, spec.values, spec.mesh, spec.point_budget)
    return None if model is None else _positioned_structured_model(model, context, frame, spec)


def _structured_frame(context: _InterphaseContext) -> _StructuredFrame:
    shape = _interphase_shape(context.transition)
    axis_index = interphase_axis_index(context.bounds)
    return _circular_structured_frame(context.bounds, shape, axis_index) if shape == "circular" else _box_structured_frame(context.bounds, shape)


def _circular_structured_frame(bounds: np.ndarray, shape: str, axis_index: int) -> _StructuredFrame:
    axes_map = (*cross_axes(axis_index), axis_index)
    extents = np.asarray([bounds[axis, 1] - bounds[axis, 0] for axis in axes_map], dtype=np.float32)
    radius = max(float(min(extents[0], extents[1]) * 0.5), MIN_AXIS_EXTENT)
    return _StructuredFrame(shape, axes_map, extents, "Cylindrical", radius)


def _box_structured_frame(bounds: np.ndarray, shape: str) -> _StructuredFrame:
    return _StructuredFrame(shape, DEFAULT_AXES_MAP, np.asarray(bounds[:, 1] - bounds[:, 0], dtype=np.float32), "Cuboid", 0.0)


def _structured_interphase_bounds_are_safe(extents: np.ndarray) -> bool:
    return bool(np.all(np.isfinite(extents)) and not np.any(extents < STRUCTURED_INTERPHASE_MIN_EXTENT_MM) and float(np.prod(extents, dtype=np.float64)) > 1e-7)


def _structured_interphase_spec(
    context: _InterphaseContext,
    frame: _StructuredFrame,
    preview: bool,
) -> _StructuredSpec:
    point_budget = STRUCTURED_INTERPHASE_PREVIEW_BUDGET if preview else STRUCTURED_INTERPHASE_FINAL_BUDGET
    cell = _interphase_cell(context.transition, context.left_recipe, context.right_recipe)
    mesh = _structured_mesh_from_spacing(context, cell)
    metrics = _structured_metrics(frame.extents, cell, mesh, point_budget)
    mesh, point_budget, lighten_info = _lightened_settings(context.family, frame.extents, cell, mesh, point_budget, metrics, preview)
    values = _structured_values(context, frame, mesh, cell)
    if context.family == "porous":
        values, lighten_info = _porous_structured_values(values, lighten_info, frame.extents, cell, mesh, point_budget, metrics, preview)
    return _StructuredSpec(_structured_mode(context.family, context.structure), values, mesh, point_budget, lighten_info)


def _interphase_cell(transition: TransitionRecipe, left_recipe: RegionRecipe, right_recipe: RegionRecipe) -> float:
    fallback = (left_recipe.cell + right_recipe.cell) * 0.5
    return max(float(getattr(transition, "interphase_cell", 1.0) or fallback), MIN_AXIS_EXTENT)


def _structured_mesh_from_spacing(context: _InterphaseContext, cell: float) -> int:
    spacing = min(float(context.left_recipe.mesh), float(context.right_recipe.mesh))
    return max(MIN_STRUCTURED_MESH, int(round(float(cell) / max(spacing, MIN_AXIS_EXTENT))))


def _structured_metrics(extents: np.ndarray, cell: float, mesh: int, point_budget: int) -> _StructuredMetrics:
    estimated_points = _structured_interphase_estimated_points(extents, cell, mesh)
    aspect = float(np.max(extents) / max(float(np.min(extents)), MIN_AXIS_EXTENT))
    return _StructuredMetrics(estimated_points, aspect, mesh, point_budget)


def _lightened_settings(
    family: str,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
    metrics: _StructuredMetrics,
    preview: bool,
) -> tuple[int, int, dict[str, Any] | None]:
    if metrics.aspect < STRUCTURED_INTERPHASE_THIN_ASPECT and metrics.estimated_points <= STRUCTURED_INTERPHASE_HEAVY_POINTS:
        return mesh, point_budget, None
    mesh = max(AUTO_LIGHTEN_MIN_MESH, min(mesh, AUTO_LIGHTEN_PREVIEW_MESH if preview else AUTO_LIGHTEN_FINAL_MESH))
    point_budget = min(point_budget, AUTO_LIGHTEN_PREVIEW_BUDGET if preview else AUTO_LIGHTEN_FINAL_BUDGET)
    return mesh, point_budget, _lighten_info("Thin/high-aspect or heavy interphase band", family, extents, cell, mesh, point_budget, metrics)


def _structured_values(
    context: _InterphaseContext,
    frame: _StructuredFrame,
    mesh: int,
    cell: float,
) -> dict[str, Any]:
    return {
        **_structured_dimension_values(frame, mesh, cell),
        **_structured_boundary_values(context, frame),
    }


def _structured_dimension_values(frame: _StructuredFrame, mesh: int, cell: float) -> dict[str, Any]:
    return {
        "length": float(frame.extents[0]),
        "width": float(frame.extents[1]),
        "height": float(frame.extents[2]),
        "mesh": mesh,
        "cell": cell,
    }


def _structured_boundary_values(context: _InterphaseContext, frame: _StructuredFrame) -> dict[str, Any]:
    return {
        "density": _interphase_density(context),
        "tpms": context.structure,
        "boundary": frame.boundary_type,
        "radius": float(frame.boundary_radius),
        "lattice_family": context.family if context.family in {"tpms", "lattice", "auxetic"} else "tpms",
        "sandwich_enabled": False,
    }


def _structured_mode(family: str, structure: str) -> str:
    return POROUS_MODE_BY_STRUCTURE.get(structure, "Normal") if family == "porous" else "Normal"


def _porous_structured_values(
    values: dict[str, Any],
    lighten_info: dict[str, Any] | None,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
    metrics: _StructuredMetrics,
    preview: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    values = {**values, **_porous_generation_values(mesh, preview)}
    lighten_info = lighten_info or _lighten_info("Porous interphase uses bounded stochastic settings", "porous", extents, cell, mesh, point_budget, metrics)
    return values, {**lighten_info, **_porous_lighten_values(values)}


def _porous_generation_values(mesh: int, preview: bool) -> dict[str, Any]:
    return {
        "_preview": True,
        "grid_size": min(mesh, POROUS_PREVIEW_GRID_SIZE if preview else POROUS_FINAL_GRID_SIZE),
        "seed_count": POROUS_SEED_COUNT,
        "random_seed": POROUS_RANDOM_SEED,
        "foam_sigma": POROUS_FOAM_SIGMA,
        "weight_scale": POROUS_WEIGHT_SCALE,
        "centroidal_iterations": POROUS_CENTROIDAL_ITERATIONS,
        "weighted_voronoi": True,
        "centroidal_voronoi": True,
    }


def _lighten_info(
    reason: str,
    family: str,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
    metrics: _StructuredMetrics,
) -> dict[str, Any]:
    return {
        "reason": reason,
        **_lighten_metric_values(metrics, mesh, point_budget),
        **_lighten_recommendation_values(family, extents, cell, mesh, point_budget),
    }


def _lighten_metric_values(metrics: _StructuredMetrics, mesh: int, point_budget: int) -> dict[str, Any]:
    return {
        "aspect_ratio": round(metrics.aspect, 2),
        "estimated_points": int(metrics.estimated_points),
        "requested_mesh": int(metrics.requested_mesh),
        "applied_mesh": int(mesh),
        "requested_point_budget": int(metrics.requested_budget),
        "applied_point_budget": int(point_budget),
    }


def _lighten_recommendation_values(
    family: str,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
) -> dict[str, Any]:
    return {
        "recommended_cell_mm": _recommended_interphase_cell(extents, cell),
        "recommendation": _interphase_recommendation_text(family, extents, cell, mesh, point_budget),
    }


def _porous_lighten_values(values: dict[str, Any]) -> dict[str, int]:
    return {
        "grid_size": int(values["grid_size"]),
        "seed_count": int(values["seed_count"]),
        "centroidal_iterations": int(values["centroidal_iterations"]),
    }


def _positioned_structured_model(
    model: GeneratedModel,
    context: _InterphaseContext,
    frame: _StructuredFrame,
    spec: _StructuredSpec,
) -> GeneratedModel:
    model.vertices = _global_vertices(np.asarray(model.vertices, dtype=np.float32), context.bounds, frame.axes_map)
    model.title = STRUCTURED_INTERPHASE_TITLE
    model.description = f"{context.family}:{spec.values['tpms']} {frame.shape} interphase"
    if spec.lighten_info:
        model.debug_label = json.dumps({"interphase_auto_lighten": spec.lighten_info}, ensure_ascii=False)
    return model


def _global_vertices(local_vertices: np.ndarray, bounds: np.ndarray, axes_map: tuple[int, int, int]) -> np.ndarray:
    if axes_map == DEFAULT_AXES_MAP:
        return local_vertices + bounds[:, 0]
    global_vertices = np.empty_like(local_vertices)
    for local_axis, global_axis in enumerate(axes_map):
        global_vertices[:, global_axis] = local_vertices[:, local_axis] + float(bounds[global_axis, 0])
    return global_vertices


def _interphase_density(context: _InterphaseContext) -> float:
    fallback = (context.left_recipe.density + context.right_recipe.density) * 0.5
    return float(getattr(context.transition, "interphase_density", 30.0) or fallback)


def _structured_interphase_estimated_points(extents: np.ndarray, cell: float, mesh: int) -> int:
    dims = np.maximum(np.asarray(extents, dtype=np.float64) / max(float(cell), MIN_AXIS_EXTENT), MIN_AXIS_EXTENT)
    counts = np.maximum(np.round(float(mesh) * dims), AUTO_LIGHTEN_MIN_MESH).astype(np.int64)
    return int(np.prod(counts, dtype=np.int64))


def _recommended_interphase_cell(extents: np.ndarray, current_cell: float) -> float:
    thin = max(float(np.min(extents)), STRUCTURED_INTERPHASE_MIN_EXTENT_MM)
    broad = max(float(np.max(extents)), thin)
    return round(float(max(float(current_cell), thin * 1.5, broad / 16.0)), 3)


def _interphase_recommendation_text(
    family: str,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
) -> str:
    base = f"Use cell >= {_recommended_interphase_cell(extents, cell):g} mm, mesh {int(mesh)} or lower, point budget <= {int(point_budget)}."
    return f"{base} For porous interphase, validate first with Solid or TPMS; then increase porous detail gradually." if family == "porous" else base


def _interphase_warning_from_model(model: GeneratedModel) -> dict[str, Any] | None:
    try:
        payload = json.loads(str(getattr(model, "debug_label", "") or "{}"))
    except Exception:
        return None
    warning = payload.get("interphase_auto_lighten")
    return warning if isinstance(warning, dict) else None


def _interphase_title(index: int) -> str:
    return f"M{index + 1} Interphase"


def _model_is_empty(model: GeneratedModel) -> bool:
    return len(np.asarray(model.vertices)) == 0 or len(np.asarray(model.faces)) == 0
