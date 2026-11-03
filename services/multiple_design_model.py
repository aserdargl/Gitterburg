from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from constants import DEFAULT_TPMS_ITEM
from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.model_service_fields import clear_generation_stage_prefix, set_generation_stage, set_generation_stage_prefix
from services.model_service_constants import FUSION_RESULT_MODES
from services.mesh_auto_policy import with_auto_mesh_resolution
from services.mesh_auto_spacing_constants import AUTO_MESH_ACTIVE_KEY
from services.merge_coordinate import build_merge_coordinate
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_ANISO_CELL_X,
    MULTIPLE_DEFAULT_ANISO_CELL_Y,
    MULTIPLE_DEFAULT_ANISO_CELL_Z,
    MULTIPLE_DEFAULT_CELL_MM,
    MULTIPLE_DEFAULT_DENSITY,
    MULTIPLE_DEFAULT_FEATURE_MM,
    MULTIPLE_DEFAULT_GRADIENT_END,
    MULTIPLE_DEFAULT_GRADIENT_START,
    MULTIPLE_DEFAULT_GRID_Z,
    MULTIPLE_DEFAULT_HEIGHT_MM,
    MULTIPLE_DEFAULT_HIERARCHIC_BLEND,
    MULTIPLE_DEFAULT_HYBRID_BLEND_WIDTH,
    MULTIPLE_DEFAULT_LENGTH_MM,
    MULTIPLE_DEFAULT_MESH_MM,
    MULTIPLE_DEFAULT_RANDOM_SEED,
    MULTIPLE_DEFAULT_SECONDARY_CELL_MM,
    MULTIPLE_DEFAULT_SEED_COUNT,
    MULTIPLE_DEFAULT_SMOOTHING_SIGMA,
    MULTIPLE_DEFAULT_SPACING_MM,
    MULTIPLE_DEFAULT_WIDTH_MM,
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY,
    MULTIPLE_FAMILY_LATTICE,
    MULTIPLE_FAMILY_POROUS,
    MULTIPLE_OVERLAY_MODE,
    MULTIPLE_OVERLAY_MODE_KEY,
    MULTIPLE_OVERLAY_REGIONS_KEY,
    MULTIPLE_REGION_FACE_INDICES_KEY,
    MULTIPLE_REGION_END_KEY,
    MULTIPLE_REGION_START_KEY,
    MULTIPLE_REGION_SUBREGIONS_KEY,
    MULTIPLE_SAMPLE_COLOR_KEY,
    MULTIPLE_SAMPLE_ANISO_CELL_X_KEY,
    MULTIPLE_SAMPLE_ANISO_CELL_Y_KEY,
    MULTIPLE_SAMPLE_ANISO_CELL_Z_KEY,
    MULTIPLE_SAMPLE_DENSITY_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_GRADIENT_AXIS_KEY,
    MULTIPLE_SAMPLE_GRADIENT_END_KEY,
    MULTIPLE_SAMPLE_GRADIENT_START_KEY,
    MULTIPLE_SAMPLE_HIER_BLEND_KEY,
    MULTIPLE_SAMPLE_HIER_SECONDARY_CELL_KEY,
    MULTIPLE_SAMPLE_HIER_SECONDARY_FAMILY_KEY,
    MULTIPLE_SAMPLE_HIER_SECONDARY_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_HYBRID_AXIS_KEY,
    MULTIPLE_SAMPLE_HYBRID_BLEND_KEY,
    MULTIPLE_SAMPLE_HYBRID_SECONDARY_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SAMPLE_MODE_VALUES_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SAMPLE_POROSITY_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
    MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VARIANTS,
    MULTIPLE_SAMPLE_VALUES_KEY,
)

ModelGenerator = Callable[[str, dict[str, Any], int | None, int | None, Any | None, bool], GeneratedModel]


@dataclass(frozen=True)
class MultipleSamplePart:
    """Mesh-only generated sample payload retained for final assembly."""

    vertices: np.ndarray
    faces: np.ndarray
    bounds: tuple[np.ndarray, np.ndarray]
    stats: MeshStats
    overlay_info: dict[str, Any] | None


def generate_multiple_model(
    values: dict[str, Any],
    generator: ModelGenerator,
    mesh_pts_override: int | None = None,
    point_budget: int | None = None,
    cancel_check: Any | None = None,
    is_preview: bool = False,
) -> GeneratedModel:
    """Generate all samples sequentially at the requested output quality."""
    samples = _sample_values(values)
    parts = _generate_sample_parts(
        samples, generator, mesh_pts_override, point_budget, cancel_check,
        is_preview, bool(values.get(AUTO_MESH_ACTIVE_KEY)),
    )
    spacing = float(values.get(MULTIPLE_SAMPLE_SPACING_KEY, MULTIPLE_DEFAULT_SPACING_MM))
    grid_x = max(int(values.get(MULTIPLE_GRID_X_KEY, len(samples)) or len(samples)), 1)
    grid_y = max(int(values.get(MULTIPLE_GRID_Y_KEY, 1) or 1), 1)
    grid_z = max(int(values.get(MULTIPLE_GRID_Z_KEY, MULTIPLE_DEFAULT_GRID_Z) or 1), 1)
    set_generation_stage("multiple assembly")
    return _assemble_multiple_model(parts, samples, spacing, grid_x, grid_y, grid_z)


def _generate_sample_parts(
    samples: list[dict[str, Any]],
    generator: ModelGenerator,
    mesh_pts_override: int | None,
    point_budget: int | None,
    cancel_check: Any | None,
    is_preview: bool,
    auto_mesh: bool,
) -> list[MultipleSamplePart]:
    parts = []
    for index, sample in enumerate(samples):
        part = _generate_sample_part(
            index,
            sample,
            len(samples),
            generator,
            mesh_pts_override,
            point_budget,
            cancel_check,
            is_preview,
            auto_mesh,
        )
        parts.append(part)
    return parts


def _generate_sample_part(
    index: int,
    sample: dict[str, Any],
    total: int,
    generator: ModelGenerator,
    mesh_pts_override: int | None,
    point_budget: int | None,
    cancel_check: Any | None,
    is_preview: bool,
    auto_mesh: bool,
) -> MultipleSamplePart:
    _raise_if_cancelled(cancel_check)
    prefix = f"multiple sample {index + 1}/{total}: {_sample_name(sample, index)}"
    set_generation_stage_prefix(prefix)
    try:
        set_generation_stage("starting")
        model = _generate_sample(sample, generator, mesh_pts_override, point_budget, cancel_check, is_preview, auto_mesh)
        part = _sample_part(model)
        del model
        return part
    finally:
        clear_generation_stage_prefix()


def _sample_part(model: GeneratedModel) -> MultipleSamplePart:
    vertices = np.asarray(model.vertices, dtype=np.float32)
    faces = np.asarray(model.faces, dtype=np.int32)
    overlay = model.overlay_info if isinstance(model.overlay_info, dict) else None
    return MultipleSamplePart(vertices, faces, _model_bounds(model), model.stats, overlay)


def _sample_values(values: dict[str, Any]) -> list[dict[str, Any]]:
    samples = values.get(MULTIPLE_SAMPLE_VALUES_KEY)
    if isinstance(samples, list) and samples:
        return [dict(sample) for sample in samples]
    return [_default_sample(0)]


def _generate_sample(
    sample: dict[str, Any],
    generator: ModelGenerator,
    mesh_pts_override: int | None,
    point_budget: int | None,
    cancel_check: Any | None,
    is_preview: bool,
    auto_mesh: bool,
) -> GeneratedModel:
    values = _values_for_sample(sample)
    if auto_mesh:
        values = with_auto_mesh_resolution(values)
    return generator(_mode_for_sample(sample), values, mesh_pts_override, point_budget, cancel_check, is_preview)


def _mode_for_sample(sample: dict[str, Any]) -> str:
    if _family(sample) == MULTIPLE_FAMILY_POROUS:
        return str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, "Stochastic Foam"))
    chain_mode = _mode_for_chain(sample)
    if chain_mode != MULTIPLE_SAMPLE_VARIANT_NORMAL:
        return chain_mode
    variant = _sample_variant(sample)
    return variant if variant in MULTIPLE_SAMPLE_VARIANTS else "Normal"


def _values_for_sample(sample: dict[str, Any]) -> dict[str, Any]:
    values = _base_values(sample)
    chain = _sample_chain(sample)
    if chain:
        return _values_for_chain(sample, values, chain)
    mode_values = _stored_mode_values(sample)
    if mode_values is not None:
        return _merge_stored_mode_values(values, mode_values)
    if _family(sample) == MULTIPLE_FAMILY_POROUS:
        values.update(_porous_values(sample))
    elif _sample_variant(sample) == "Gradient":
        values.update(_gradient_values(sample))
    elif _sample_variant(sample) == "Hybrid":
        values.update(_hybrid_values(sample, values))
    elif _sample_variant(sample) == "Anisotropic":
        values.update(_anisotropic_values(sample))
    elif _sample_variant(sample) == "Hierarchic":
        values.update(_hierarchic_values(sample))
    return values


def _values_for_chain(sample: dict[str, Any], values: dict[str, Any], chain: list[str]) -> dict[str, Any]:
    for mode in chain:
        values = _values_for_chain_step(sample, values, mode)
    if "Gradient" in chain and _mode_for_chain(sample) != "Gradient":
        values[MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY] = True
    return values


def _values_for_chain_step(sample: dict[str, Any], values: dict[str, Any], mode: str) -> dict[str, Any]:
    stored = _stored_chain_mode_values(sample, mode)
    if stored is not None:
        return _merge_stored_mode_values(values, stored)
    return _fallback_mode_values(sample, values, mode)


def _fallback_mode_values(sample: dict[str, Any], values: dict[str, Any], mode: str) -> dict[str, Any]:
    if mode == "Gradient":
        values.update(_gradient_values(sample))
    elif mode == "Hybrid":
        values.update(_hybrid_values(sample, values))
    elif mode == "Anisotropic":
        values.update(_anisotropic_values(sample))
    elif mode == "Hierarchic":
        values.update(_hierarchic_values(sample))
    return values


def _merge_stored_mode_values(base_values: dict[str, Any], mode_values: dict[str, Any]) -> dict[str, Any]:
    values = dict(mode_values)
    values.update(base_values)
    return values


def _stored_mode_values(sample: dict[str, Any]) -> dict[str, Any] | None:
    variant = _sample_variant(sample)
    values = sample.get(MULTIPLE_SAMPLE_MODE_VALUES_KEY)
    if variant == MULTIPLE_SAMPLE_VARIANT_NORMAL or not isinstance(values, dict):
        return None
    return dict(values)


def _stored_chain_mode_values(sample: dict[str, Any], mode: str) -> dict[str, Any] | None:
    values = sample.get(MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY)
    if not isinstance(values, dict) or not isinstance(values.get(mode), dict):
        return None
    return dict(values[mode])


def _mode_for_chain(sample: dict[str, Any]) -> str:
    chain = _sample_chain(sample)
    structural = [mode for mode in chain if mode != "Gradient"]
    if structural:
        return structural[-1]
    return chain[-1] if chain else MULTIPLE_SAMPLE_VARIANT_NORMAL


def _sample_chain(sample: dict[str, Any]) -> list[str]:
    chain = sample.get(MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY)
    if not isinstance(chain, list):
        return []
    return [str(mode) for mode in chain if str(mode) in MULTIPLE_SAMPLE_VARIANTS]


def _sample_variant(sample: dict[str, Any]) -> str:
    variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
    return variant if variant in MULTIPLE_SAMPLE_VARIANTS else MULTIPLE_SAMPLE_VARIANT_NORMAL


def _gradient_values(sample: dict[str, Any]) -> dict[str, Any]:
    axis = str(sample.get(MULTIPLE_SAMPLE_GRADIENT_AXIS_KEY, "Z")).lower()
    values = _inactive_gradient_values(sample)
    values[f"grad_{axis if axis in {'x', 'y', 'z'} else 'z'}"] = True
    values[f"{axis if axis in {'x', 'y', 'z'} else 'z'}_start"] = _float(sample, MULTIPLE_SAMPLE_GRADIENT_START_KEY, MULTIPLE_DEFAULT_GRADIENT_START)
    values[f"{axis if axis in {'x', 'y', 'z'} else 'z'}_end"] = _float(sample, MULTIPLE_SAMPLE_GRADIENT_END_KEY, MULTIPLE_DEFAULT_GRADIENT_END)
    return values


def _inactive_gradient_values(sample: dict[str, Any]) -> dict[str, Any]:
    return {
        "gradient_mode": "density", "gradient_coord_system": "cartesian",
        "cell": _float(sample, "cell", MULTIPLE_DEFAULT_CELL_MM),
        "cp_density": MULTIPLE_DEFAULT_DENSITY,
        "gradient_helical_enabled": False, "gradient_helical_turns": 1.0,
        "gradient_helical_soft": False, "gradient_helical_softness": 1.1,
        "grad_x": False, "x_start": MULTIPLE_DEFAULT_GRADIENT_START, "x_end": MULTIPLE_DEFAULT_GRADIENT_END,
        "grad_y": False, "y_start": MULTIPLE_DEFAULT_GRADIENT_START, "y_end": MULTIPLE_DEFAULT_GRADIENT_END,
        "grad_z": False, "z_start": MULTIPLE_DEFAULT_GRADIENT_START, "z_end": MULTIPLE_DEFAULT_GRADIENT_END,
    }


def _anisotropic_values(sample: dict[str, Any]) -> dict[str, Any]:
    return {
        "cell_x": _float(sample, MULTIPLE_SAMPLE_ANISO_CELL_X_KEY, MULTIPLE_DEFAULT_ANISO_CELL_X),
        "cell_y": _float(sample, MULTIPLE_SAMPLE_ANISO_CELL_Y_KEY, MULTIPLE_DEFAULT_ANISO_CELL_Y),
        "cell_z": _float(sample, MULTIPLE_SAMPLE_ANISO_CELL_Z_KEY, MULTIPLE_DEFAULT_ANISO_CELL_Z),
    }


def _hierarchic_values(sample: dict[str, Any]) -> dict[str, Any]:
    return {
        "primary_cell": _float(sample, "cell", MULTIPLE_DEFAULT_CELL_MM),
        "secondary_cell": _float(sample, MULTIPLE_SAMPLE_HIER_SECONDARY_CELL_KEY, MULTIPLE_DEFAULT_SECONDARY_CELL_MM),
        "blend_ratio": _float(sample, MULTIPLE_SAMPLE_HIER_BLEND_KEY, MULTIPLE_DEFAULT_HIERARCHIC_BLEND),
        "secondary_family": _hierarchic_family(sample),
        "tpms_secondary": str(sample.get(MULTIPLE_SAMPLE_HIER_SECONDARY_STRUCTURE_KEY, DEFAULT_TPMS_ITEM)),
    }


def _hybrid_values(sample: dict[str, Any], base_values: dict[str, Any]) -> dict[str, Any]:
    return {
        "merge_axis": str(sample.get(MULTIPLE_SAMPLE_HYBRID_AXIS_KEY, "Z")),
        "structures": _hybrid_structures(sample, base_values),
        "merge_regions": [_hybrid_merge_region(sample)],
    }


def _hybrid_structures(sample: dict[str, Any], base_values: dict[str, Any]) -> list[dict[str, Any]]:
    primary = _hybrid_structure(sample, base_values["tpms"], base_values["lattice_family"])
    secondary = _hybrid_structure(sample, sample.get(MULTIPLE_SAMPLE_HYBRID_SECONDARY_STRUCTURE_KEY, DEFAULT_TPMS_ITEM), "tpms")
    return [primary, secondary]


def _hybrid_structure(sample: dict[str, Any], structure: Any, family: str) -> dict[str, Any]:
    return {"name": str(structure), "family": family, "tpms": str(structure), "density": _float(sample, "density", MULTIPLE_DEFAULT_DENSITY), "cell": _float(sample, "cell", MULTIPLE_DEFAULT_CELL_MM), "custom_enabled": False, "custom_equation": ""}


def _hybrid_merge_region(sample: dict[str, Any]) -> dict[str, Any]:
    return {"method": "smoothstep", "parameters": {"blend_width": _float(sample, MULTIPLE_SAMPLE_HYBRID_BLEND_KEY, MULTIPLE_DEFAULT_HYBRID_BLEND_WIDTH)}}


def _hierarchic_family(sample: dict[str, Any]) -> str:
    family = str(sample.get(MULTIPLE_SAMPLE_HIER_SECONDARY_FAMILY_KEY, "tpms")).lower()
    return family if family in {MULTIPLE_FAMILY_LATTICE, "tpms"} else "tpms"


def _base_values(sample: dict[str, Any]) -> dict[str, Any]:
    family = _family(sample)
    return {
        "length": _float(sample, "length", MULTIPLE_DEFAULT_LENGTH_MM),
        "width": _float(sample, "width", MULTIPLE_DEFAULT_WIDTH_MM),
        "height": _float(sample, "height", MULTIPLE_DEFAULT_HEIGHT_MM),
        MULTIPLE_SAMPLE_MESH_KEY: _float(sample, MULTIPLE_SAMPLE_MESH_KEY, MULTIPLE_DEFAULT_MESH_MM),
        "boundary": "Cuboid",
        "radius": 0.0,
        "density": _float(sample, "density", MULTIPLE_DEFAULT_DENSITY),
        "cell": _float(sample, "cell", _default_cell(family)),
        "tpms": str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, DEFAULT_TPMS_ITEM)),
        "lattice_family": family,
    }


def _porous_values(sample: dict[str, Any]) -> dict[str, Any]:
    structure = str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, "Stochastic Foam"))
    values = {"random_seed": _float(sample, "random_seed", MULTIPLE_DEFAULT_RANDOM_SEED)}
    if structure == "Stochastic Foam":
        values["foam_sigma"] = _float(sample, "smoothing_sigma", MULTIPLE_DEFAULT_SMOOTHING_SIGMA)
    else:
        values["seed_count"] = _float(sample, "seed_count", MULTIPLE_DEFAULT_SEED_COUNT)
    return values


def _assemble_multiple_model(
    parts: list[MultipleSamplePart],
    samples: list[dict[str, Any]],
    spacing: float,
    grid_x: int,
    grid_y: int,
    grid_z: int,
) -> GeneratedModel:
    vertices, faces, bounds, ranges = _combined_mesh(parts, samples, spacing, grid_x, grid_y)
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=_combined_stats(parts),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="Multiple Samples",
        title="Multiple",
        description=_description(samples),
        profile=_profile(samples, parts, bounds, grid_x, grid_y, grid_z),
        grid_min=tuple(bounds[0]),
        grid_max=tuple(bounds[1]),
        grid_shape=(len(parts), 1, 1),
        overlay_info={MULTIPLE_OVERLAY_MODE_KEY: MULTIPLE_OVERLAY_MODE, MULTIPLE_OVERLAY_REGIONS_KEY: ranges},
    )


def _combined_mesh(
    parts: list[MultipleSamplePart],
    samples: list[dict[str, Any]],
    spacing: float,
    grid_x: int,
    grid_y: int,
) -> tuple[np.ndarray, np.ndarray, tuple[np.ndarray, np.ndarray], list[dict[str, Any]]]:
    vertices, faces, ranges, offset, face_offset = [], [], [], 0, 0
    cell = _grid_cell_size(parts, spacing)
    for index, part in enumerate(parts):
        shifted = _shifted_vertices(part, _sample_origin(samples[index], index, grid_x, grid_y, cell))
        vertices.append(shifted)
        faces.append(part.faces + offset)
        ranges.append(_face_range(samples[index], part, face_offset))
        offset += len(shifted)
        face_offset += len(part.faces)
    combined_vertices = np.vstack(vertices).astype(np.float32, copy=False)
    combined_faces = np.vstack(faces).astype(np.int32, copy=False)
    return combined_vertices, combined_faces, _bounds(combined_vertices), ranges


def _shifted_vertices(part: MultipleSamplePart, origin: tuple[float, float, float]) -> np.ndarray:
    vertices = part.vertices.copy()
    lower, _upper = part.bounds
    vertices += np.asarray(origin, dtype=np.float32) - lower.astype(np.float32)
    return vertices


def _grid_cell_size(parts: list[MultipleSamplePart], spacing: float) -> tuple[float, float, float]:
    extents = [part.bounds[1] - part.bounds[0] for part in parts]
    maximum = np.max(np.asarray(extents, dtype=np.float32), axis=0)
    return tuple(float(value + spacing) for value in maximum)


def _sample_origin(
    sample: dict[str, Any],
    index: int,
    grid_x: int,
    grid_y: int,
    cell: tuple[float, float, float],
) -> tuple[float, float, float]:
    if _has_manual_origin(sample):
        return _manual_origin(sample)
    column = index % max(grid_x, 1)
    row = (index // max(grid_x, 1)) % max(grid_y, 1)
    layer = index // (max(grid_x, 1) * max(grid_y, 1))
    return float(column * cell[0]), float(row * cell[1]), float(layer * cell[2])


def _has_manual_origin(sample: dict[str, Any]) -> bool:
    if sample.get(MULTIPLE_SAMPLE_ORIGIN_MODE_KEY) == MULTIPLE_SAMPLE_ORIGIN_AUTO:
        return False
    keys = (MULTIPLE_SAMPLE_ORIGIN_X_KEY, MULTIPLE_SAMPLE_ORIGIN_Y_KEY, MULTIPLE_SAMPLE_ORIGIN_Z_KEY)
    return any(key in sample for key in keys)


def _manual_origin(sample: dict[str, Any]) -> tuple[float, float, float]:
    return (
        _float(sample, MULTIPLE_SAMPLE_ORIGIN_X_KEY, 0.0),
        _float(sample, MULTIPLE_SAMPLE_ORIGIN_Y_KEY, 0.0),
        _float(sample, MULTIPLE_SAMPLE_ORIGIN_Z_KEY, 0.0),
    )


def _face_range(sample: dict[str, Any], part: MultipleSamplePart, start: int) -> dict[str, Any]:
    count = len(part.faces)
    region = {
        "name": str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, "")),
        "family": _family(sample),
        "structure": str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, "")),
        "color": str(sample.get(MULTIPLE_SAMPLE_COLOR_KEY, "")),
        MULTIPLE_REGION_START_KEY: start,
        MULTIPLE_REGION_END_KEY: start + count,
    }
    subregions = _sample_subregions(part, start)
    if subregions:
        region[MULTIPLE_REGION_SUBREGIONS_KEY] = subregions
    return region


def _sample_subregions(part: MultipleSamplePart, start: int) -> list[dict[str, Any]]:
    overlay = part.overlay_info
    if not _is_sequential_overlay(overlay):
        return []
    local_indices = _sequential_region_indices(part, overlay)
    return _subregions_from_indices(local_indices, overlay.get("structures", []), start)


def _is_sequential_overlay(overlay: dict[str, Any] | None) -> bool:
    return isinstance(overlay, dict) and overlay.get("mode") in FUSION_RESULT_MODES and bool(overlay.get("structures"))


def _sequential_region_indices(part: MultipleSamplePart, overlay: dict[str, Any]) -> np.ndarray:
    centers = _part_face_centers(part)
    lengths = part.bounds[1] - part.bounds[0]
    coordinate = build_merge_coordinate(
        str(overlay.get("axis", "Z")),
        centers[:, 0] - part.bounds[0][0],
        centers[:, 1] - part.bounds[0][1],
        centers[:, 2] - part.bounds[0][2],
        [float(value) for value in lengths],
    )
    return np.searchsorted(np.asarray(overlay.get("boundaries", []), dtype=np.float32), coordinate.values, side="right")


def _part_face_centers(part: MultipleSamplePart) -> np.ndarray:
    if len(part.faces) == 0:
        return np.empty((0, 3), dtype=np.float32)
    return np.mean(part.vertices[part.faces], axis=1, dtype=np.float32)


def _subregions_from_indices(
    local_indices: np.ndarray,
    structures: list[dict[str, Any]],
    start: int,
) -> list[dict[str, Any]]:
    subregions = []
    for index, structure in enumerate(structures):
        faces = np.nonzero(local_indices == index)[0]
        color = str(structure.get("color", ""))
        if faces.size and color:
            subregions.append({"color": color, MULTIPLE_REGION_FACE_INDICES_KEY: (faces + start).astype(int).tolist()})
    return subregions


def _combined_stats(parts: list[MultipleSamplePart]) -> MeshStats:
    stats = [part.stats for part in parts]
    count = max(len(stats), 1)
    return MeshStats(
        relative_density=sum(float(item.relative_density) for item in stats) / count,
        porosity=sum(float(item.porosity) for item in stats) / count,
        solid_volume=sum(float(item.solid_volume) for item in stats),
        surface_area=sum(float(item.surface_area) for item in stats),
    )


def _profile(
    samples: list[dict[str, Any]],
    parts: list[MultipleSamplePart],
    bounds: tuple[np.ndarray, np.ndarray],
    grid_x: int,
    grid_y: int,
    grid_z: int,
) -> dict[str, Any]:
    return {
        "multiple_sample_count": len(samples),
        "multiple_grid_x": int(grid_x),
        "multiple_grid_y": int(grid_y),
        "multiple_grid_z": int(grid_z),
        "multiple_samples": [_sample_summary(sample, parts[index]) for index, sample in enumerate(samples)],
        "multiple_bounds": [bounds[0].tolist(), bounds[1].tolist()],
    }


def _sample_summary(sample: dict[str, Any], part: MultipleSamplePart) -> dict[str, Any]:
    return {
        "name": str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, "")),
        "family": _family(sample),
        "structure": str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, "")),
        MULTIPLE_SAMPLE_DENSITY_KEY: float(part.stats.relative_density),
        MULTIPLE_SAMPLE_POROSITY_KEY: float(part.stats.porosity),
        MULTIPLE_SAMPLE_SURFACE_AREA_KEY: float(part.stats.surface_area),
        MULTIPLE_SAMPLE_SOLID_VOLUME_KEY: float(part.stats.solid_volume),
    }


def _description(samples: list[dict[str, Any]]) -> str:
    names = ", ".join(str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, "")) or f"S{index + 1}" for index, sample in enumerate(samples))
    return f"Multiple sample layout: {names}"


def _sample_name(sample: dict[str, Any], index: int) -> str:
    return str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, "") or f"S{index + 1}")


def _raise_if_cancelled(cancel_check: Any | None) -> None:
    if cancel_check is not None and bool(cancel_check()):
        from services.model_service import GenerationCancelledError
        from services.worker_messages import GENERATION_CANCELLED_MESSAGE

        raise GenerationCancelledError(GENERATION_CANCELLED_MESSAGE)


def _model_bounds(model: GeneratedModel) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size:
        return np.min(vertices, axis=0), np.max(vertices, axis=0)
    return np.asarray(model.grid_min, dtype=float), np.asarray(model.grid_max, dtype=float)


def _bounds(vertices: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return np.min(vertices, axis=0), np.max(vertices, axis=0)


def _family(sample: dict[str, Any]) -> str:
    family = str(sample.get(MULTIPLE_SAMPLE_FAMILY_KEY, "tpms")).strip().lower()
    return family if family in {MULTIPLE_FAMILY_LATTICE, MULTIPLE_FAMILY_POROUS} else "tpms"


def _float(sample: dict[str, Any], key: str, default: float) -> float:
    return float(sample.get(key, default) or default)


def _default_cell(family: str) -> float:
    return MULTIPLE_DEFAULT_FEATURE_MM if family == MULTIPLE_FAMILY_POROUS else MULTIPLE_DEFAULT_CELL_MM


def _default_sample(index: int) -> dict[str, Any]:
    return {
        MULTIPLE_SAMPLE_NAME_KEY: f"S{index + 1}",
        MULTIPLE_SAMPLE_FAMILY_KEY: "tpms",
        MULTIPLE_SAMPLE_STRUCTURE_KEY: DEFAULT_TPMS_ITEM,
        MULTIPLE_SAMPLE_VARIANT_KEY: MULTIPLE_SAMPLE_VARIANT_NORMAL,
        MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY: [],
    }
