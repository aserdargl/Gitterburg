from __future__ import annotations

import logging
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Union

import numpy as np
from scipy.ndimage import binary_dilation, gaussian_filter

_log = logging.getLogger(__name__)

from core.analysis import MeshStats, calculate_mesh_stats, extract_solid_mesh, find_density_threshold
from core.grid import build_graded_grid, build_grid
from core.libraries import auxetic_library, evaluate_custom_equation, extract_equation_parameters, lattice_library, parse_custom_parameters, tpms_library
from mode_catalog import FUSION_METHOD_DEFAULTS
from core.porous import (
    advanced_voronoi_field,
    stochastic_foam_field,
    voronoi_distance_field,
)
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.import_geometry import build_imported_boundary, fit_mesh_to_box
from services.merge_methods import MergeContext, MergeFieldState, get_merge_method


class GenerationCancelledError(RuntimeError):
    pass


def _raise_if_cancelled(cancel_check: Any | None) -> None:
    if cancel_check is not None and bool(cancel_check()):
        raise GenerationCancelledError("Generation cancelled.")


def _evaluate_family_field(
    family: str,
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    if family == "auxetic":
        return auxetic_library(name, x_grid, y_grid, z_grid)
    if family == "lattice":
        return lattice_library(name, x_grid, y_grid, z_grid)
    return tpms_library(name, x_grid, y_grid, z_grid)


def _evaluate_porous_field(
    name: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    shape: tuple[int, int, int],
    seed_count: int = 24,
    random_seed: int = 42,
    foam_sigma: float = 1.6,
    scale: float = 1.0,
    weight_scale: float = 0.35,
    centroidal_iterations: int = 2,
    weighted_voronoi: bool = True,
    centroidal_voronoi: bool = True,
) -> tuple[np.ndarray, str]:
    scale = max(float(scale), 1e-6)
    if name == "Stochastic Foam":
        sigma = max(float(foam_sigma) / scale, 0.25)
        return stochastic_foam_field(shape, sigma, random_seed), "Foam Field"
    if name == "Advanced Voronoi":
        return (
            advanced_voronoi_field(
                real_x * scale,
                real_y * scale,
                real_z * scale,
                (np.asarray(lengths, dtype=np.float32) * scale).tolist(),
                seed_count,
                random_seed,
                weight_scale=weight_scale,
                centroidal_iterations=centroidal_iterations,
                weighted=weighted_voronoi,
                centroidal=centroidal_voronoi,
            ),
            "Advanced Voronoi",
        )
    scaled_lengths = (np.asarray(lengths, dtype=np.float32) * scale).tolist()
    return (
        voronoi_distance_field(real_x * scale, real_y * scale, real_z * scale, scaled_lengths, seed_count, random_seed),
        "Voronoi Metric",
    )


def _evaluate_structure_field(
    structure: dict[str, Any],
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> tuple[np.ndarray, str | None]:
    family = structure.get("family", "tpms")
    generator_name = str(structure.get("tpms", structure.get("name", "Gyroid")))
    if structure.get("custom_enabled") and structure.get("custom_equation", "").strip():
        return (
            evaluate_custom_equation(
                structure["custom_equation"],
                x_grid,
                y_grid,
                z_grid,
                parse_custom_parameters(structure.get("custom_parameters", "")),
            ),
            None,
        )
    if family == "porous":
        return _evaluate_porous_field(
            generator_name,
            real_x,
            real_y,
            real_z,
            lengths,
            x_grid.shape,
            seed_count=int(structure.get("seed_count", 24)),
            random_seed=int(structure.get("random_seed", 42)),
            foam_sigma=float(structure.get("foam_sigma", 1.6)),
            scale=float(structure.get("scale", 1.0)),
            weight_scale=float(structure.get("weight_scale", 0.35)),
            centroidal_iterations=int(structure.get("centroidal_iterations", 2)),
            weighted_voronoi=bool(structure.get("weighted_voronoi", True)),
            centroidal_voronoi=bool(structure.get("centroidal_voronoi", True)),
        )
    return _evaluate_family_field(family, generator_name, x_grid, y_grid, z_grid), None


def _normalized_merge_coordinate(
    axis: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> np.ndarray:
    axis = str(axis or "Z").upper()
    if axis == "X":
        return real_x / max(float(lengths[0]), 1e-9)
    if axis == "Y":
        return real_y / max(float(lengths[1]), 1e-9)
    return real_z / max(float(lengths[2]), 1e-9)


def _evaluate_merge_structure(
    structure: dict[str, Any],
    eval_x_grid: np.ndarray,
    eval_y_grid: np.ndarray,
    eval_z_grid: np.ndarray,
    eval_real_x: np.ndarray,
    eval_real_y: np.ndarray,
    eval_real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    mask: np.ndarray,
) -> MergeFieldState:
    cell = structure.get("cell")
    if cell is not None:
        local_cell = max(float(cell), 1e-9)
        eval_x_grid = (2.0 * np.pi * eval_real_x / local_cell).astype(np.float32, copy=False)
        eval_y_grid = (2.0 * np.pi * eval_real_y / local_cell).astype(np.float32, copy=False)
        eval_z_grid = (2.0 * np.pi * eval_real_z / local_cell).astype(np.float32, copy=False)
        if str(structure.get("family", "")).lower() == "porous" and "scale" not in structure:
            structure = {**structure, "scale": 1.0 / local_cell}
    field_values, porous_label = _evaluate_structure_field(
        structure,
        eval_x_grid,
        eval_y_grid,
        eval_z_grid,
        eval_real_x,
        eval_real_y,
        eval_real_z,
        lengths,
    )
    density = float(structure.get("density", 30.0))
    threshold = find_density_threshold(field_values, mask, density)
    threshold_field = np.full(field_values.shape, threshold, dtype=np.float32)
    return MergeFieldState(
        name=str(structure.get("name", structure.get("tpms", "Structure"))),
        family=str(structure.get("family", "tpms")),
        raw_field=np.asarray(field_values, dtype=np.float32),
        threshold=threshold_field,
        signed_field=np.abs(np.asarray(field_values, dtype=np.float32)) - threshold_field,
        description_lines=[porous_label] if porous_label else [],
    )


def _build_sequential_merge(
    mode: str,
    structures: list[dict[str, Any]],
    merge_regions: list[dict[str, Any]],
    axis: str,
    eval_x_grid: np.ndarray,
    eval_y_grid: np.ndarray,
    eval_z_grid: np.ndarray,
    eval_real_x: np.ndarray,
    eval_real_y: np.ndarray,
    eval_real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str]:
    if len(structures) < 2:
        raise ValueError(f"{mode} requires at least 2 structures.")

    structure_states = [
        _evaluate_merge_structure(
            structure,
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            mask,
        )
        for structure in structures
    ]
    coord = _normalized_merge_coordinate(axis, eval_real_x, eval_real_y, eval_real_z, lengths).astype(np.float32, copy=False)
    configured_boundaries = np.asarray(
        merge_regions[0].get("boundaries", []) if merge_regions else [],
        dtype=np.float32,
    )
    if configured_boundaries.size >= len(structure_states) - 1:
        boundaries = np.clip(configured_boundaries[: len(structure_states) - 1], 0.0, 1.0)
    else:
        boundaries = np.linspace(0.0, 1.0, len(structure_states) + 1)[1:-1]
    composite = structure_states[0]
    equation_blocks = []

    for index, right_state in enumerate(structure_states[1:]):
        region_config = merge_regions[index] if index < len(merge_regions) else {}
        method = get_merge_method(str(region_config.get("method", "smoothstep")))
        params = method.default_parameters()
        params.update(region_config.get("parameters", {}))
        params.setdefault("blend_width", region_config.get("blend_width", params.get("blend_width", 0.16)))
        context = MergeContext(
            axis=str(axis).upper(),
            coord=coord,
            real_x=eval_real_x,
            real_y=eval_real_y,
            real_z=eval_real_z,
            lengths=tuple(float(v) for v in lengths),
            boundary_position=float(boundaries[index]),
            region_index=index,
            total_regions=len(structure_states) - 1,
        )
        composite = method.apply(composite, right_state, context, params)
        equation_blocks.append(
            method.description_block(
                f"Merge Region {index + 1}",
                structure_states[index].name,
                right_state.name,
                params,
            )
        )

    visualization_field = composite.threshold.astype(np.float32, copy=False)
    description = " -> ".join(
        f"{structure['name']} ({structure.get('family', 'tpms')})"
        for structure in structures
    )
    return (
        composite.raw_field.astype(np.float32, copy=False),
        composite.threshold.astype(np.float32, copy=False),
        composite.as_signed().astype(np.float32, copy=False),
        description,
        "\n\n".join(equation_blocks),
    )


def _build_porous_custom_globals(
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    shape: tuple[int, int, int],
    parameter_values: dict[str, float],
) -> dict[str, object]:
    seed_count = int(round(parameter_values.get("seed_count", values.get("seed_count", 24))))
    random_seed = int(round(parameter_values.get("random_seed", values.get("random_seed", 42))))
    foam_sigma = float(parameter_values.get("sigma", values.get("foam_sigma", 1.6)))

    nearest = None
    second = None
    foam_field = None

    def d1(_x=None, _y=None, _z=None):
        nonlocal nearest, second
        if nearest is None:
            rng = np.random.default_rng(random_seed)
            lengths_arr = np.asarray(lengths, dtype=np.float32)
            seeds = rng.random((int(seed_count), 3), dtype=np.float32) * lengths_arr
            nearest_local = np.full(real_x.shape, np.inf, dtype=np.float32)
            second_local = np.full(real_x.shape, np.inf, dtype=np.float32)
            for sx, sy, sz in seeds:
                dist = np.sqrt((real_x - sx) ** 2 + (real_y - sy) ** 2 + (real_z - sz) ** 2).astype(np.float32, copy=False)
                better = dist < nearest_local
                second_local = np.where(better, nearest_local, np.minimum(second_local, dist))
                nearest_local = np.where(better, dist, nearest_local)
            nearest = nearest_local
            second = second_local
        return nearest

    def d2(_x=None, _y=None, _z=None):
        nonlocal second
        if second is None:
            _ = d1()
        return second

    def foam(_x=None, _y=None, _z=None, sigma=None):
        nonlocal foam_field
        sigma_value = float(foam_sigma if sigma is None else sigma)
        if foam_field is None or sigma is not None:
            foam_field = stochastic_foam_field(shape, sigma_value, random_seed)
        return foam_field

    return {
        "d1": d1,
        "d2": d2,
        "foam": foam,
    }


@dataclass
class GeneratedModel:
    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thickness_field: Union[np.ndarray, float]
    visualization_field: Union[np.ndarray, float, None]
    visualization_label: str
    title: str
    description: str
    profile: dict[str, float]
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    grid_shape: tuple[int, int, int]
    debug_label: str = ""
    overlay_info: dict[str, Any] | None = None


PLATE_MODES = {"Waffle Slabs", "Folded Plate Structures", "Shell Structures"}
MULTIBODY_MODES = {"Multibody", "Standard", "Advanced", "Hybrid"}
FUSION_SEQUENTIAL_MODES = set(FUSION_METHOD_DEFAULTS)


def _is_multibody_request(mode: str, values: dict[str, Any]) -> bool:
    if mode in {"Multibody", "Standard", "Advanced"}:
        return True
    if mode != "Hybrid":
        return False
    if values.get("advanced_mode"):
        return True
    if values.get("lattice_family") == "multibody":
        return True
    return "bodies" in values


def _periodic_centered_distance(coord: np.ndarray, spacing: float) -> np.ndarray:
    spacing = max(float(spacing), 1e-6)
    return np.abs(((coord + 0.5 * spacing) % spacing) - 0.5 * spacing)


def _repeated_local_coordinate(coord: np.ndarray, span: float, repeat_count: float) -> np.ndarray:
    repeats = max(int(round(repeat_count)), 1)
    tile_span = max(float(span) / repeats, 1e-6)
    return np.mod(coord, tile_span)


def _repeated_normalized_coordinate(coord: np.ndarray, span: float, repeat_count: float) -> np.ndarray:
    tile_coord = _repeated_local_coordinate(coord, span, repeat_count)
    tile_span = max(float(span) / max(int(round(repeat_count)), 1), 1e-6)
    return ((tile_coord / tile_span) - 0.5) * 2.0


def _build_waffle_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    top_thickness = float(values["plate_thickness"])
    rib_width = float(values["rib_width"])
    rib_depth = float(values["rib_depth"])
    spacing_x = float(values["spacing_x"])
    spacing_y = float(values["spacing_y"])
    edge_margin = max(float(values.get("edge_margin", 0.0)), 0.0)
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)
    repeat_y = max(int(round(values.get("pattern_repeat_y", 1))), 1)

    top_bottom = height - top_thickness
    rib_bottom = max(top_bottom - rib_depth, 0.0)
    top_mid_z = height - 0.5 * top_thickness
    rib_mid_z = rib_bottom + 0.5 * rib_depth
    top_plate = np.abs(real_z - top_mid_z) - 0.5 * top_thickness
    within_height = np.abs(real_z - rib_mid_z) - 0.5 * rib_depth
    local_x = _repeated_local_coordinate(real_x, length, repeat_x)
    local_y = _repeated_local_coordinate(real_y, width, repeat_y)
    dx = _periodic_centered_distance(local_x - edge_margin, spacing_x)
    dy = _periodic_centered_distance(local_y - edge_margin, spacing_y)
    rib_x = np.maximum(dx - 0.5 * rib_width, within_height)
    rib_y = np.maximum(dy - 0.5 * rib_width, within_height)
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(np.minimum.reduce([top_plate, rib_x, rib_y]), side_clip)


def _build_folded_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    thickness = float(values["plate_thickness"])
    fold_count = max(int(round(values["fold_count"])), 1)
    amplitude = float(values["fold_amplitude"])
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)

    tile_x = _repeated_local_coordinate(real_x, length, repeat_x)
    tile_span = max(length / repeat_x, 1e-6)
    period = tile_span / fold_count
    phase = np.mod(tile_x, period) / max(period, 1e-9)
    triangle = 1.0 - 4.0 * np.abs(phase - 0.5)
    mid = (0.5 * height) + amplitude * triangle
    shell_band = np.abs(real_z - mid) - 0.5 * thickness
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(shell_band, side_clip)


def _build_shell_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    thickness = float(values["plate_thickness"])
    rise = float(values["shell_rise"])
    shell_type = str(values.get("shell_type", "Dome"))
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)
    repeat_y = max(int(round(values.get("pattern_repeat_y", 1))), 1)

    nx = _repeated_normalized_coordinate(real_x, length, repeat_x)
    ny = _repeated_normalized_coordinate(real_y, width, repeat_y)
    base_z = 0.5 * height

    if shell_type == "Barrel Vault":
        profile = np.clip(1.0 - nx**2, 0.0, None)
        mid = base_z + rise * profile
    elif shell_type == "Hypar":
        mid = base_z + rise * (nx * ny)
    else:
        profile = np.clip(1.0 - nx**2 - ny**2, 0.0, None)
        mid = base_z + rise * profile

    shell_band = np.abs(real_z - mid) - 0.5 * thickness
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(shell_band, side_clip)


def _sandwich_signed_field(
    real_z: np.ndarray,
    sample_height: float,
    panel_thickness: float,
) -> np.ndarray:
    height = max(float(sample_height), 1e-9)
    thickness = min(max(float(panel_thickness), 0.0), height)
    if thickness <= 0.0:
        return np.ones_like(real_z, dtype=np.float32)

    bottom_panel = np.maximum(-real_z, real_z - thickness)
    top_start = max(height - thickness, 0.0)
    top_panel = np.maximum(top_start - real_z, real_z - height)
    return np.minimum(bottom_panel, top_panel).astype(np.float32, copy=False)


def _footprint_boundary_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    boundary_type = str(boundary_type or "Cuboid")
    if boundary_type in {"Cylindrical", "Spherical"}:
        cx = float(lengths[0]) * 0.5
        cy = float(lengths[1]) * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(float(lengths[0]), float(lengths[1])) * 0.5
        return (np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2) - radius).astype(np.float32, copy=False)
    return np.maximum.reduce([
        -real_x,
        real_x - float(lengths[0]),
        -real_y,
        real_y - float(lengths[1]),
    ]).astype(np.float32, copy=False)


def _object_boundary_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    boundary_type = str(boundary_type or "Cuboid")
    z_caps = np.maximum(-real_z, real_z - float(lengths[2]))
    if boundary_type == "Cylindrical":
        radial = _footprint_boundary_field(real_x, real_y, lengths, boundary_type, radius_value)
        return np.maximum(radial, z_caps).astype(np.float32, copy=False)
    if boundary_type == "Spherical":
        cx = float(lengths[0]) * 0.5
        cy = float(lengths[1]) * 0.5
        cz = float(lengths[2]) * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(float(lengths[0]), float(lengths[1]), float(lengths[2])) * 0.5
        sphere = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) - radius
        return sphere.astype(np.float32, copy=False)
    return np.maximum.reduce([
        -real_x,
        real_x - float(lengths[0]),
        -real_y,
        real_y - float(lengths[1]),
        -real_z,
        real_z - float(lengths[2]),
    ]).astype(np.float32, copy=False)


def _outward_sandwich_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
    panel_thickness: float,
) -> np.ndarray:
    thickness = min(max(float(panel_thickness), 0.0), max(float(lengths[2]), 1e-9))
    if thickness <= 0.0:
        return np.ones_like(real_z, dtype=np.float32)
    bottom_panel = np.maximum(-real_z, real_z - thickness)
    top_start = float(lengths[2]) + thickness
    top_end = float(lengths[2]) + 2.0 * thickness
    top_panel = np.maximum(top_start - real_z, real_z - top_end)
    footprint = _footprint_boundary_field(real_x, real_y, lengths, boundary_type, radius_value)
    return np.minimum(
        np.maximum(bottom_panel, footprint),
        np.maximum(top_panel, footprint),
    ).astype(np.float32, copy=False)


def _sandwich_panel_density_pct(mode: str, values: dict[str, Any]) -> float:
    if mode == "Gradient" and values.get("gradient_mode") == "cell_pitch":
        return float(np.clip(values.get("cp_density", 30.0), 0.1, 99.9))
    if mode != "Gradient":
        return float(np.clip(values.get("density", 30.0), 0.1, 99.9))

    active_pairs: list[tuple[float, float]] = []
    for axis_key in ("x", "y", "z"):
        if values.get(f"grad_{axis_key}") or (axis_key == "z" and values.get("gradient_helical_enabled")):
            active_pairs.append((
                float(values.get(f"{axis_key}_start", 30.0)),
                float(values.get(f"{axis_key}_end", 30.0)),
            ))
    if not active_pairs:
        return 30.0
    axis_midpoints = [(start + end) * 0.5 for start, end in active_pairs]
    return float(np.clip(sum(axis_midpoints) / len(axis_midpoints), 0.1, 99.9))


def _apply_sandwich_panels(
    signed_field: np.ndarray,
    boundary_field: np.ndarray,
    real_z: np.ndarray,
    sample_height: float,
    panel_thickness: float,
) -> np.ndarray:
    sandwich_field = _sandwich_signed_field(real_z, sample_height, panel_thickness)
    combined = np.minimum(np.asarray(signed_field, dtype=np.float32), sandwich_field)
    return np.maximum(combined, boundary_field)


def _dilate_mask_1voxel(mask: np.ndarray) -> np.ndarray:
    """Dilate a 3D boolean mask by 1 voxel (6-connectivity)."""
    return binary_dilation(mask, iterations=1)


def _multibody_shape_mask(
    shape: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    sx: float = 1.0,
    sy: float = 1.0,
    sz: float = 1.0,
    ox: float = 0.0,
    oy: float = 0.0,
    oz: float = 0.0,
    x_lo: float | None = None,
    x_hi: float | None = None,
    y_lo: float | None = None,
    y_hi: float | None = None,
    z_lo: float | None = None,
    z_hi: float | None = None,
) -> np.ndarray:
    if x_lo is not None and x_hi is not None and y_lo is not None and y_hi is not None and z_lo is not None and z_hi is not None:
        cx = (float(x_lo) + float(x_hi)) / 2.0
        cy = (float(y_lo) + float(y_hi)) / 2.0
        cz = (float(z_lo) + float(z_hi)) / 2.0
        hx = max((float(x_hi) - float(x_lo)) / 2.0, 1e-9)
        hy = max((float(y_hi) - float(y_lo)) / 2.0, 1e-9)
        hz = max((float(z_hi) - float(z_lo)) / 2.0, 1e-9)
    else:
        lx, ly, lz = [max(float(v), 1e-9) for v in lengths]
        cx = 0.5 * lx + float(ox)
        cy = 0.5 * ly + float(oy)
        cz = 0.5 * lz + float(oz)
        hx = max(0.5 * lx * float(sx), 1e-9)
        hy = max(0.5 * ly * float(sy), 1e-9)
        hz = max(0.5 * lz * float(sz), 1e-9)
    nx = (real_x - cx) / hx
    ny = (real_y - cy) / hy
    nz = (real_z - cz) / hz
    shape_name = str(shape or "Cuboid")
    if shape_name == "Cylinder":
        return (nx * nx + ny * ny <= 1.0) & (np.abs(nz) <= 1.0)
    if shape_name == "Sphere":
        return nx * nx + ny * ny + nz * nz <= 1.0
    return (np.abs(nx) <= 1.0) & (np.abs(ny) <= 1.0) & (np.abs(nz) <= 1.0)


def _multibody_imported_mask(
    imported_geometry: Any,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    sx: float,
    sy: float,
    sz: float,
) -> np.ndarray:
    target_lengths = np.array(
        [float(lengths[0]) * float(sx), float(lengths[1]) * float(sy), float(lengths[2]) * float(sz)],
        dtype=float,
    )
    fitted_mesh = fit_mesh_to_box(imported_geometry.mesh, target_lengths)
    translation = (np.array(lengths, dtype=float) - target_lengths) / 2.0
    fitted_mesh.points = fitted_mesh.points + translation
    try:
        import pyvista as pv

        sample_points = np.column_stack([real_x.ravel(), real_y.ravel(), real_z.ravel()])
        cloud = pv.PolyData(sample_points)
        cloud = cloud.compute_implicit_distance(fitted_mesh, inplace=False)
        distances = np.asarray(cloud["implicit_distance"], dtype=float).reshape(real_x.shape)
        return distances <= 0
    except Exception as exc:
        raise ValueError("Imported geometry mask computation failed.") from exc


def _append_mesh(
    all_vertices: list[np.ndarray],
    all_faces: list[np.ndarray],
    vertices: np.ndarray,
    faces: np.ndarray,
) -> None:
    if vertices.size == 0 or faces.size == 0:
        return
    offset = sum(chunk.shape[0] for chunk in all_vertices)
    all_vertices.append(vertices)
    all_faces.append(faces + offset)


def _build_multibody_model(
    values: dict[str, Any],
    mesh_pts: int,
    point_budget: int | None,
    t_total: float,
    cancel_check: Any | None = None,
) -> GeneratedModel:
    lengths = [float(values["length"]), float(values["width"]), float(values["height"])]
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = float(values.get("sandwich_thickness", 0.0)) if sandwich_enabled else 0.0
    grid_lengths = [lengths[0], lengths[1], lengths[2] + (2.0 * sandwich_thickness if sandwich_enabled else 0.0)]
    cell_size = np.array(grid_lengths, dtype=float)
    dims = [1.0, 1.0, 1.0]

    t0 = perf_counter()
    x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
        cell_size,
        dims,
        mesh_pts,
        "Cuboid",
        0.0,
        max_total_points=point_budget,
    )
    timings = {"grid": perf_counter() - t0}
    _raise_if_cancelled(cancel_check)
    object_real_z = real_z - sandwich_thickness if sandwich_enabled else real_z
    boundary_field = _object_boundary_field(real_x, real_y, object_real_z, lengths, "Cuboid", 0.0)

    t0 = perf_counter()
    bodies = values.get("bodies", [])
    body_masks: list[np.ndarray] = []
    for body in bodies:
        _raise_if_cancelled(cancel_check)
        if body.get("shape") == "Imported" and body.get("imported_geometry") is not None:
            x_lo_b = body.get("x_lo"); x_hi_b = body.get("x_hi")
            y_lo_b = body.get("y_lo"); y_hi_b = body.get("y_hi")
            z_lo_b = body.get("z_lo"); z_hi_b = body.get("z_hi")
            if None not in (x_lo_b, x_hi_b, y_lo_b, y_hi_b, z_lo_b, z_hi_b):
                _sx = max(float(x_hi_b) - float(x_lo_b), 1e-9) / max(lengths[0], 1e-9)
                _sy = max(float(y_hi_b) - float(y_lo_b), 1e-9) / max(lengths[1], 1e-9)
                _sz = max(float(z_hi_b) - float(z_lo_b), 1e-9) / max(lengths[2], 1e-9)
            else:
                _sx = float(body.get("sx", 1.0))
                _sy = float(body.get("sy", 1.0))
                _sz = float(body.get("sz", 1.0))
            body_masks.append(
                _multibody_imported_mask(
                    body.get("imported_geometry"),
                    real_x, real_y, object_real_z,
                    lengths, _sx, _sy, _sz,
                )
            )
        else:
            body_masks.append(
                _multibody_shape_mask(
                    body.get("shape", "Cuboid"),
                    real_x,
                    real_y,
                    object_real_z,
                    lengths,
                    x_lo=body.get("x_lo"),
                    x_hi=body.get("x_hi"),
                    y_lo=body.get("y_lo"),
                    y_hi=body.get("y_hi"),
                    z_lo=body.get("z_lo"),
                    z_hi=body.get("z_hi"),
                )
            )
    shell_masks: list[np.ndarray] = []
    nested_shells = bool(values.get("nested_shells"))
    for index, (body, current_mask) in enumerate(zip(bodies, body_masks)):
        shell_mask = np.asarray(current_mask, dtype=bool)
        if nested_shells:
            next_mask = np.asarray(body_masks[index + 1], dtype=bool) if index + 1 < len(body_masks) else None
            if next_mask is not None:
                shell_mask = shell_mask & ~next_mask
        else:
            cut_keys = (
                body.get("cut_x_lo"),
                body.get("cut_x_hi"),
                body.get("cut_y_lo"),
                body.get("cut_y_hi"),
                body.get("cut_z_lo"),
                body.get("cut_z_hi"),
            )
            if all(value is not None for value in cut_keys):
                cut_mask = _multibody_shape_mask(
                    "Cuboid",
                    real_x,
                    real_y,
                    object_real_z,
                    lengths,
                    x_lo=body.get("cut_x_lo"),
                    x_hi=body.get("cut_x_hi"),
                    y_lo=body.get("cut_y_lo"),
                    y_hi=body.get("cut_y_hi"),
                    z_lo=body.get("cut_z_lo"),
                    z_hi=body.get("cut_z_hi"),
                )
                shell_mask = shell_mask & ~np.asarray(cut_mask, dtype=bool)
        shell_masks.append(shell_mask)
    combined_mask = np.zeros_like(mask, dtype=bool)
    visualization_field = np.zeros_like(real_x, dtype=np.float32)
    for index, shell_mask in enumerate(shell_masks, start=1):
        combined_mask |= shell_mask
        visualization_field = np.where(shell_mask, float(index), visualization_field)
    timings["field"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)

    t0 = perf_counter()
    vertices_parts: list[np.ndarray] = []
    faces_parts: list[np.ndarray] = []
    body_signed_fields: list[np.ndarray] = []
    for body_index, (body, shell_mask) in enumerate(zip(bodies, shell_masks)):
        _raise_if_cancelled(cancel_check)
        if not np.any(shell_mask):
            body_signed_fields.append(np.ones_like(real_x, dtype=np.float32))
            continue
        cell = max(float(body.get("cell", 1.0)), 1e-6)
        x_eval = real_x / cell
        y_eval = real_y / cell
        z_eval = object_real_z / cell
        raw_field, _ = _evaluate_structure_field(body, x_eval, y_eval, z_eval, real_x, real_y, object_real_z, lengths)
        threshold = find_density_threshold(raw_field, shell_mask, float(body.get("density", 30.0)))
        signed_local = (np.abs(raw_field) - threshold).astype(np.float32, copy=False)
        # Force a 1-voxel solid ring at the inner boundary so marching cubes generates
        # a closing cap exactly at the next body's outer surface — eliminates the gap.
        # When outer shell is disabled, open up the outer skin of each shell by forcing
        # the outermost voxel layer to positive (air), exposing the internal lattice.
        if not values.get("outer_shell", True):
            outer_skin = _dilate_mask_1voxel(~shell_mask) & shell_mask
            signed_local = np.where(outer_skin, np.abs(signed_local) + np.float32(0.001), signed_local)
        signed_field = np.where(shell_mask, signed_local, np.float32(1.0)).astype(np.float32, copy=False)
        body_signed_fields.append(signed_field)
        vertices, faces = extract_solid_mesh(signed_field, real_x, real_y, real_z)
        _append_mesh(vertices_parts, faces_parts, vertices, faces)
    if values.get("sandwich_enabled"):
        sandwich_signed = _outward_sandwich_signed_field(
            real_x,
            real_y,
            real_z,
            lengths,
            "Cuboid",
            0.0,
            sandwich_thickness,
        )
        panel_vertices, panel_faces = extract_solid_mesh(sandwich_signed, real_x, real_y, real_z)
        _append_mesh(vertices_parts, faces_parts, panel_vertices, panel_faces)
        body_signed_fields.append(sandwich_signed)
        visualization_field = np.where(sandwich_signed < 0.0, float(len(bodies) + 1), visualization_field)
    if vertices_parts:
        vertices = np.vstack(vertices_parts).astype(np.float32, copy=False)
        faces = np.vstack(faces_parts).astype(np.int32, copy=False)
    else:
        vertices = np.empty((0, 3), dtype=np.float32)
        faces = np.empty((0, 3), dtype=np.int32)
    timings["mesh_extract"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)

    t0 = perf_counter()
    signed_union = np.ones_like(real_x, dtype=np.float32)
    for signed_field in body_signed_fields:
        signed_union = np.minimum(signed_union, signed_field)
    stats = calculate_mesh_stats(
        np.zeros_like(signed_union, dtype=np.float32),
        0.0,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override=signed_union,
    )
    timings["stats"] = perf_counter() - t0
    timings["total"] = perf_counter() - t_total

    body_desc = " -> ".join(
        f"{body.get('name', f'Body {index + 1}')} [{body.get('family', 'tpms')}:{body.get('tpms', '')}] ({body.get('shape', 'Cuboid')})"
        for index, body in enumerate(bodies)
    )
    merge_desc = " | ".join(
        f"{body.get('name', f'Body {index + 1}')}->{bodies[index + 1].get('name', f'Body {index + 2}')}:{body.get('merge_to_next', '')}"
        for index, body in enumerate(bodies[:-1])
    )
    description = body_desc if not merge_desc else f"{body_desc} | {merge_desc}"
    if values.get("sandwich_enabled"):
        description = f"{description} | Sandwich={float(values.get('sandwich_thickness', 0.0)):.3g} mm"
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=0.0,
        visualization_field=visualization_field,
        visualization_label="Body Index",
        title=_build_title("Multibody", values),
        description=description,
        profile=timings,
        grid_min=(float(np.min(real_x)), float(np.min(real_y)), float(np.min(real_z))),
        grid_max=(float(np.max(real_x)), float(np.max(real_y)), float(np.max(real_z))),
        grid_shape=tuple(int(v) for v in combined_mask.shape),
    )


def _build_void_fill_model(
    values: dict[str, Any],
    mesh_pts: int,
    point_budget: int | None,
    t_total: float,
    cancel_check: Any | None = None,
) -> GeneratedModel:
    """Bi-material void-fill: Material 2 fills the pores of Material 1."""
    lengths = [float(values["length"]), float(values["width"]), float(values["height"])]
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = float(values.get("sandwich_thickness", 0.0)) if sandwich_enabled else 0.0
    grid_lengths = [lengths[0], lengths[1], lengths[2] + (2.0 * sandwich_thickness if sandwich_enabled else 0.0)]
    cell_size = np.array(grid_lengths, dtype=float)
    dims = [1.0, 1.0, 1.0]

    t0 = perf_counter()
    x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
        cell_size,
        dims,
        mesh_pts,
        "Cuboid",
        0.0,
        max_total_points=point_budget,
    )
    timings = {"grid": perf_counter() - t0}
    _raise_if_cancelled(cancel_check)
    object_real_z = real_z - sandwich_thickness if sandwich_enabled else real_z

    mat1 = values["mat1"]
    mat2 = values["mat2"]

    t0 = perf_counter()
    # --- Evaluate Material 1 over the whole sample ---
    cell1 = max(float(mat1.get("cell", 2.0)), 1e-6)
    field1, _ = _evaluate_structure_field(
        mat1,
        real_x / cell1, real_y / cell1, object_real_z / cell1,
        real_x, real_y, object_real_z,
        lengths,
    )
    object_mask = _object_boundary_field(real_x, real_y, object_real_z, lengths, "Cuboid", 0.0) <= 0
    threshold1 = find_density_threshold(field1, object_mask, float(mat1.get("density", 30.0)))
    solid1_mask = object_mask & (np.abs(field1) < threshold1)
    void_mask = object_mask & ~solid1_mask

    # Signed field for mat1 (negative inside solid region)
    signed1 = np.where(object_mask, np.abs(field1) - threshold1, 1.0).astype(np.float32, copy=False)

    # --- Evaluate Material 2 inside the void region only ---
    if np.any(void_mask):
        cell2 = max(float(mat2.get("cell", 2.0)), 1e-6)
        field2, _ = _evaluate_structure_field(
            mat2,
            real_x / cell2, real_y / cell2, object_real_z / cell2,
            real_x, real_y, object_real_z,
            lengths,
        )
        threshold2 = find_density_threshold(field2, void_mask, float(mat2.get("density", 30.0)))
        solid2_mask = void_mask & (np.abs(field2) < threshold2)
        # Keep mat2 signed field only within the void; outside set to +1 (air / no solid)
        signed2 = np.where(void_mask, np.abs(field2) - threshold2, 1.0).astype(np.float32, copy=False)
    else:
        solid2_mask = np.zeros_like(mask, dtype=bool)
        signed2 = np.ones_like(real_x, dtype=np.float32)
    timings["field"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)

    t0 = perf_counter()
    vertices_parts: list[np.ndarray] = []
    faces_parts: list[np.ndarray] = []

    v1, f1 = extract_solid_mesh(signed1, real_x, real_y, real_z)
    _append_mesh(vertices_parts, faces_parts, v1, f1)
    if np.any(solid2_mask):
        v2, f2 = extract_solid_mesh(signed2, real_x, real_y, real_z)
        _append_mesh(vertices_parts, faces_parts, v2, f2)
    sandwich_signed = None
    if values.get("sandwich_enabled"):
        sandwich_signed = _outward_sandwich_signed_field(
            real_x,
            real_y,
            real_z,
            lengths,
            "Cuboid",
            0.0,
            sandwich_thickness,
        )
        v3, f3 = extract_solid_mesh(sandwich_signed, real_x, real_y, real_z)
        _append_mesh(vertices_parts, faces_parts, v3, f3)

    if vertices_parts:
        vertices = np.vstack(vertices_parts).astype(np.float32, copy=False)
        faces = np.vstack(faces_parts).astype(np.int32, copy=False)
    else:
        vertices = np.empty((0, 3), dtype=np.float32)
        faces = np.empty((0, 3), dtype=np.int32)
    timings["mesh_extract"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)

    # Visualization field: 1 = mat1 solid, 2 = mat2 void infill, 0 = air
    viz_field = np.where(solid1_mask, 1.0, np.where(solid2_mask, 2.0, 0.0)).astype(np.float32)
    if sandwich_signed is not None:
        viz_field = np.where(sandwich_signed < 0.0, 3.0, viz_field)

    t0 = perf_counter()
    # For stats: union of both signed fields
    signed_union = np.minimum(signed1, signed2)
    if sandwich_signed is not None:
        signed_union = np.minimum(signed_union, sandwich_signed)
    stats = calculate_mesh_stats(
        np.zeros_like(signed_union, dtype=np.float32),
        0.0,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override=signed_union,
    )
    timings["stats"] = perf_counter() - t0
    timings["total"] = perf_counter() - t_total

    mat1_name = mat1.get("tpms", "Material 1")
    mat2_name = mat2.get("tpms", "Material 2")
    description = (
        f"Void Fill — {mat1_name} (base, {mat1.get('density', 30):.0f}% density) "
        f"+ {mat2_name} infilled in voids ({mat2.get('density', 30):.0f}% density)"
    )
    if values.get("sandwich_enabled"):
        description = f"{description} | Sandwich={float(values.get('sandwich_thickness', 0.0)):.3g} mm"
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=0.0,
        visualization_field=viz_field,
        visualization_label="Material (1=Base, 2=Void Fill)",
        title=f"Void Fill — {mat1_name} + {mat2_name}",
        description=description,
        profile=timings,
        grid_min=(float(np.min(real_x)), float(np.min(real_y)), float(np.min(real_z))),
        grid_max=(float(np.max(real_x)), float(np.max(real_y)), float(np.max(real_z))),
        grid_shape=tuple(int(v) for v in mask.shape),
    )


def _gradient_coordinates(
    system: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
) -> dict[str, tuple[str, np.ndarray]]:
    cx, cy, cz = lengths[0] / 2.0, lengths[1] / 2.0, lengths[2] / 2.0
    dx = real_x - cx
    dy = real_y - cy
    dz = real_z - cz

    radial_xy = np.sqrt(dx**2 + dy**2)
    spherical_r = np.sqrt(dx**2 + dy**2 + dz**2)
    safe_r = np.where(spherical_r == 0, 1e-9, spherical_r)
    azimuth = np.arctan2(dy, dx)
    polar = np.arccos(np.clip(dz / safe_r, -1.0, 1.0))

    if system == "cylindrical":
        return {
            "x": ("Radial", radial_xy),
            "y": ("Axial", real_z),
            "z": ("Angular", azimuth),
        }
    if system == "spherical":
        return {
            "x": ("Radial", spherical_r),
            "y": ("Polar", polar),
            "z": ("Azimuth", azimuth),
        }
    return {
        "x": ("X", real_x),
        "y": ("Y", real_y),
        "z": ("Z", real_z),
    }


def _rotate_pair(a: np.ndarray, b: np.ndarray, angle: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    cos_a = np.cos(angle)
    sin_a = np.sin(angle)
    return cos_a * a - sin_a * b, sin_a * a + cos_a * b


def _apply_twist(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    system: str,
    components: dict[str, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    px = x_grid.copy()
    py = y_grid.copy()
    pz = z_grid.copy()
    rx = real_x.copy() - lengths[0] * 0.5
    ry = real_y.copy() - lengths[1] * 0.5
    rz = real_z.copy() - lengths[2] * 0.5

    px -= (float(np.min(px)) + float(np.max(px))) * 0.5
    py -= (float(np.min(py)) + float(np.max(py))) * 0.5
    pz -= (float(np.min(pz)) + float(np.max(pz))) * 0.5

    if system == "cartesian":
        x_norm = real_x / max(float(lengths[0]), 1e-9)
        y_norm = real_y / max(float(lengths[1]), 1e-9)
        z_norm = real_z / max(float(lengths[2]), 1e-9)

        if abs(float(components.get("x", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("x", 0.0))) * x_norm
            py, pz = _rotate_pair(py, pz, angle)
            ry, rz = _rotate_pair(ry, rz, angle)
        if abs(float(components.get("y", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("y", 0.0))) * y_norm
            px, pz = _rotate_pair(px, pz, angle)
            rx, rz = _rotate_pair(rx, rz, angle)
        if abs(float(components.get("z", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("z", 0.0))) * z_norm
            px, py = _rotate_pair(px, py, angle)
            rx, ry = _rotate_pair(rx, ry, angle)
    else:
        dx = real_x - lengths[0] * 0.5
        dy = real_y - lengths[1] * 0.5
        radial = np.sqrt(dx**2 + dy**2)
        max_radial = max(float(np.max(radial)), 1e-9)
        azimuth = (np.arctan2(dy, dx) + np.pi) / (2.0 * np.pi)
        axial = real_z / max(float(lengths[2]), 1e-9)
        total_angle = np.zeros_like(real_x, dtype=float)
        total_angle += np.radians(float(components.get("radial", 0.0))) * (radial / max_radial)
        total_angle += np.radians(float(components.get("axial", 0.0))) * axial
        if system == "spherical":
            spherical = np.sqrt(dx**2 + dy**2 + (real_z - lengths[2] * 0.5) ** 2)
            safe_spherical = np.where(spherical == 0, 1e-9, spherical)
            polar = np.clip((real_z - lengths[2] * 0.5) / safe_spherical, -1.0, 1.0)
            total_angle += np.radians(float(components.get("polar", 0.0))) * (np.arccos(polar) / np.pi)
            total_angle += np.radians(float(components.get("azimuth", 0.0))) * azimuth
        else:
            total_angle += np.radians(float(components.get("angular", 0.0))) * azimuth
        px, py = _rotate_pair(px, py, total_angle)
        rx, ry = _rotate_pair(rx, ry, total_angle)

    px += (float(np.min(x_grid)) + float(np.max(x_grid))) * 0.5
    py += (float(np.min(y_grid)) + float(np.max(y_grid))) * 0.5
    pz += (float(np.min(z_grid)) + float(np.max(z_grid))) * 0.5
    rx += lengths[0] * 0.5
    ry += lengths[1] * 0.5
    rz += lengths[2] * 0.5
    return px, py, pz, rx, ry, rz


def _apply_twist_to_vertices(
    vertices: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    system: str,
    components: dict[str, float],
) -> np.ndarray:
    if len(vertices) == 0:
        return vertices

    verts = np.asarray(vertices, dtype=np.float32).copy()
    rx = verts[:, 0] - lengths[0] * 0.5
    ry = verts[:, 1] - lengths[1] * 0.5
    rz = verts[:, 2] - lengths[2] * 0.5

    if system == "cartesian":
        x_norm = verts[:, 0] / max(float(lengths[0]), 1e-9)
        y_norm = verts[:, 1] / max(float(lengths[1]), 1e-9)
        z_norm = verts[:, 2] / max(float(lengths[2]), 1e-9)

        if abs(float(components.get("x", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("x", 0.0))) * x_norm
            ry, rz = _rotate_pair(ry, rz, angle)
        if abs(float(components.get("y", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("y", 0.0))) * y_norm
            rx, rz = _rotate_pair(rx, rz, angle)
        if abs(float(components.get("z", 0.0))) > 1e-9:
            angle = np.radians(float(components.get("z", 0.0))) * z_norm
            rx, ry = _rotate_pair(rx, ry, angle)
    else:
        dx = verts[:, 0] - lengths[0] * 0.5
        dy = verts[:, 1] - lengths[1] * 0.5
        radial = np.sqrt(dx**2 + dy**2)
        max_radial = max(float(np.max(radial)), 1e-9)
        azimuth = (np.arctan2(dy, dx) + np.pi) / (2.0 * np.pi)
        axial = verts[:, 2] / max(float(lengths[2]), 1e-9)
        total_angle = np.zeros(len(verts), dtype=np.float32)
        total_angle += np.radians(float(components.get("radial", 0.0))) * (radial / max_radial)
        total_angle += np.radians(float(components.get("axial", 0.0))) * axial
        if system == "spherical":
            spherical = np.sqrt(dx**2 + dy**2 + (verts[:, 2] - lengths[2] * 0.5) ** 2)
            safe_spherical = np.where(spherical == 0, 1e-9, spherical)
            polar = np.clip((verts[:, 2] - lengths[2] * 0.5) / safe_spherical, -1.0, 1.0)
            total_angle += np.radians(float(components.get("polar", 0.0))) * (np.arccos(polar) / np.pi)
            total_angle += np.radians(float(components.get("azimuth", 0.0))) * azimuth
        else:
            total_angle += np.radians(float(components.get("angular", 0.0))) * azimuth
        rx, ry = _rotate_pair(rx, ry, total_angle)

    twisted = np.column_stack([
        rx + lengths[0] * 0.5,
        ry + lengths[1] * 0.5,
        rz + lengths[2] * 0.5,
    ]).astype(np.float32, copy=False)
    return twisted


def generate_model(
    mode: str,
    values: dict[str, Any],
    mesh_pts_override: int | None = None,
    point_budget: int | None = None,
    cancel_check: Any | None = None,
) -> GeneratedModel:
    if mode in ADVANCED_POROUS_MODES:
        _validate_values(mode, values)
        return get_advanced_porous_generator(mode).generate(values)

    t_total = perf_counter()
    timings: dict[str, float] = {}
    _validate_values(mode, values)
    _raise_if_cancelled(cancel_check)
    lengths = [values["length"], values["width"], values["height"]]
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = float(values.get("sandwich_thickness", 0.0)) if sandwich_enabled else 0.0
    grid_lengths = [lengths[0], lengths[1], lengths[2] + (2.0 * sandwich_thickness if sandwich_enabled else 0.0)]
    mesh_pts = mesh_pts_override if mesh_pts_override is not None else values["mesh"]

    if _is_multibody_request(mode, values):
        if values.get("advanced_mode"):
            return _build_void_fill_model(values, mesh_pts, point_budget, t_total, cancel_check=cancel_check)
        return _build_multibody_model(values, mesh_pts, point_budget, t_total, cancel_check=cancel_check)

    if mode in PLATE_MODES:
        t0 = perf_counter()
        dims = [1.0, 1.0, 1.0]
        cell_size = np.array(grid_lengths, dtype=float)
        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
            cell_size,
            dims,
            mesh_pts,
            "Cuboid",
            0.0,
            max_total_points=point_budget,
        )
        timings["grid"] = perf_counter() - t0
        _raise_if_cancelled(cancel_check)
        object_real_z = real_z - sandwich_thickness if sandwich_enabled else real_z

        t0 = perf_counter()
        if mode == "Waffle Slabs":
            signed_field = _build_waffle_signed_field(real_x, real_y, object_real_z, values)
            visualization_label = "Waffle Depth"
            visualization_field = np.clip(values["height"] - object_real_z, 0.0, None)
            description = (
                f"top={values['plate_thickness']:.1f} mm | rib={values['rib_width']:.1f}x{values['rib_depth']:.1f} mm"
                f" | repeat={int(round(values.get('pattern_repeat_x', 1)))}x{int(round(values.get('pattern_repeat_y', 1)))}"
            )
        elif mode == "Folded Plate Structures":
            signed_field = _build_folded_signed_field(real_x, real_y, object_real_z, values)
            visualization_label = "Fold Profile"
            visualization_field = object_real_z
            description = (
                f"folds={int(round(values['fold_count']))} | amp={values['fold_amplitude']:.1f} mm"
                f" | repeat_x={int(round(values.get('pattern_repeat_x', 1)))}"
            )
        else:
            signed_field = _build_shell_signed_field(real_x, real_y, object_real_z, values)
            visualization_label = "Shell Elevation"
            visualization_field = object_real_z
            description = (
                f"{values['shell_type']} | rise={values['shell_rise']:.1f} mm"
                f" | repeat={int(round(values.get('pattern_repeat_x', 1)))}x{int(round(values.get('pattern_repeat_y', 1)))}"
            )
        if values.get("sandwich_enabled"):
            sandwich_field = _outward_sandwich_signed_field(
                real_x,
                real_y,
                real_z,
                lengths,
                "Cuboid",
                0.0,
                sandwich_thickness,
            )
            signed_field = np.minimum(signed_field.astype(np.float32, copy=False), sandwich_field)
        timings["field"] = perf_counter() - t0
        _raise_if_cancelled(cancel_check)

        t0 = perf_counter()
        vertices, faces = extract_solid_mesh(signed_field, real_x, real_y, real_z)
        timings["mesh_extract"] = perf_counter() - t0
        _raise_if_cancelled(cancel_check)

        t0 = perf_counter()
        stats = calculate_mesh_stats(
            np.zeros_like(signed_field, dtype=np.float32),
            0.0,
            mask,
            cell_size,
            dims,
            point_counts,
            faces,
            vertices,
            signed_field_override=signed_field,
        )
        timings["stats"] = perf_counter() - t0
        timings["total"] = perf_counter() - t_total

        return GeneratedModel(
            vertices=vertices,
            faces=faces,
            stats=stats,
            thickness_field=0.0,
            visualization_field=visualization_field.astype(np.float32, copy=False),
            visualization_label=visualization_label,
            title=_build_title(mode, values),
            description=description,
            profile=timings,
            grid_min=(float(np.min(real_x)), float(np.min(real_y)), float(np.min(real_z))),
            grid_max=(float(np.max(real_x)), float(np.max(real_y)), float(np.max(real_z))),
            grid_shape=tuple(int(v) for v in signed_field.shape),
        )

    boundary_type = values["boundary"]
    radius_value = values.get("radius", 0)
    imported_geometry = values.get("imported_geometry")
    lattice_family = values.get("lattice_family", "tpms")
    if lattice_family == "auxetic":
        lattice_eval = auxetic_library
    elif lattice_family == "lattice":
        lattice_eval = lattice_library
    else:
        lattice_eval = tpms_library
    visualization_field: Union[np.ndarray, float, None] = None
    visualization_label = "Density Gradient"
    signed_field_override: np.ndarray | None = None

    # ── Build grid ──────────────────────────────────────────────────────────
    t0 = perf_counter()
    if mode == "Anisotropic":
        cell_size = [values["cell_x"], values["cell_y"], values["cell_z"]]
        dims = [lengths[0] / cell_size[0], lengths[1] / cell_size[1], grid_lengths[2] / cell_size[2]]
        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
            cell_size, dims, mesh_pts, "Cuboid" if sandwich_enabled else boundary_type, radius_value, max_total_points=point_budget
        )
    elif mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}:
        cell_size = values["cell"]
        dims = [lengths[0] / max(cell_size, 1e-9), lengths[1] / max(cell_size, 1e-9), grid_lengths[2] / max(cell_size, 1e-9)]
        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
            cell_size, dims, mesh_pts, "Cuboid" if sandwich_enabled else boundary_type, radius_value, max_total_points=point_budget
        )

    elif mode == "Graded":
        grade_mode = values.get("grade_mode", "mm")
        x_s, x_e = values["gr_xs"], values["gr_xe"]
        y_s, y_e = values["gr_ys"], values["gr_ye"]
        z_s, z_e = values["gr_zs"], values["gr_ze"]

        if grade_mode == "count":
            start_cell = np.array([lengths[0] / x_s, lengths[1] / y_s, lengths[2] / z_s])
            end_cell   = np.array([lengths[0] / x_e, lengths[1] / y_e, lengths[2] / z_e])
        else:
            start_cell = np.array([x_s, y_s, z_s])
            end_cell   = np.array([x_e, y_e, z_e])

        avg_cell = (start_cell + end_cell) / 2.0
        dims = (np.array(grid_lengths) / np.maximum(avg_cell, 1e-9)).tolist()
        cell_size = avg_cell

        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_graded_grid(
            start_cell, end_cell, grid_lengths, mesh_pts, "Cuboid" if sandwich_enabled else boundary_type, radius_value, max_total_points=point_budget
        )
        lx = max(float(lengths[0]), 1e-9)
        ly = max(float(lengths[1]), 1e-9)
        lz = max(float(lengths[2]), 1e-9)
        object_real_z_preview = real_z - sandwich_thickness if sandwich_enabled else real_z
        local_cx = start_cell[0] + (end_cell[0] - start_cell[0]) * (real_x / lx)
        local_cy = start_cell[1] + (end_cell[1] - start_cell[1]) * (real_y / ly)
        local_cz = start_cell[2] + (end_cell[2] - start_cell[2]) * (np.clip(object_real_z_preview, 0.0, lengths[2]) / lz)
        visualization_field = np.cbrt(np.maximum(local_cx * local_cy * local_cz, 1e-12))
        visualization_label = "Local Cell Size"

    elif mode == "Gradient" and values.get("gradient_mode") == "cell_pitch":
        base = values["cell"]
        lx, ly, lz = lengths
        # Active axes: cell size derived from count; inactive axes: uniform base cell
        xs = lx / values["x_start"] if values.get("grad_x") else base
        xe = lx / values["x_end"]   if values.get("grad_x") else base
        ys = ly / values["y_start"] if values.get("grad_y") else base
        ye = ly / values["y_end"]   if values.get("grad_y") else base
        zs = lz / values["z_start"] if values.get("grad_z") else base
        ze = lz / values["z_end"]   if values.get("grad_z") else base
        start_cell = np.array([xs, ys, zs])
        end_cell   = np.array([xe, ye, ze])
        avg_cell   = (start_cell + end_cell) / 2.0
        dims       = (np.array(grid_lengths) / np.maximum(avg_cell, 1e-9)).tolist()
        cell_size  = avg_cell
        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_graded_grid(
            start_cell, end_cell, grid_lengths, mesh_pts, "Cuboid" if sandwich_enabled else boundary_type, radius_value, max_total_points=point_budget
        )
        lx = max(float(lengths[0]), 1e-9)
        ly = max(float(lengths[1]), 1e-9)
        lz = max(float(lengths[2]), 1e-9)
        object_real_z_preview = real_z - sandwich_thickness if sandwich_enabled else real_z
        local_cx = start_cell[0] + (end_cell[0] - start_cell[0]) * (real_x / lx)
        local_cy = start_cell[1] + (end_cell[1] - start_cell[1]) * (real_y / ly)
        local_cz = start_cell[2] + (end_cell[2] - start_cell[2]) * (np.clip(object_real_z_preview, 0.0, lengths[2]) / lz)
        visualization_field = np.cbrt(np.maximum(local_cx * local_cy * local_cz, 1e-12))
        visualization_label = "Local Cell Size"

    else:
        cell_size = values["cell"]
        dims = [lengths[0] / cell_size, lengths[1] / cell_size, grid_lengths[2] / cell_size]
        x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts = build_grid(
            cell_size, dims, mesh_pts, "Cuboid" if sandwich_enabled else boundary_type, radius_value, max_total_points=point_budget
        )

    timings["grid"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    object_real_z = real_z - sandwich_thickness if sandwich_enabled else real_z

    if imported_geometry is not None:
        t0 = perf_counter()
        mask, boundary_field, _ = build_imported_boundary(
            imported_geometry,
            real_x,
            real_y,
            object_real_z,
            np.array(lengths, dtype=float),
            float(values.get("boundary_padding", 0.0)),
        )
        timings["imported_boundary"] = perf_counter() - t0
        _raise_if_cancelled(cancel_check)
    elif sandwich_enabled:
        boundary_field = _object_boundary_field(real_x, real_y, object_real_z, lengths, boundary_type, radius_value)
        mask = boundary_field <= 0

    eval_x_grid = x_grid
    eval_y_grid = y_grid
    eval_z_grid = z_grid
    eval_real_x = real_x
    eval_real_y = real_y
    eval_real_z = object_real_z
    if values.get("twist_enabled"):
        eval_x_grid, eval_y_grid, eval_z_grid, eval_real_x, eval_real_y, eval_real_z = _apply_twist(
            x_grid,
            y_grid,
            z_grid,
            real_x,
            real_y,
            real_z,
            lengths,
            values.get("twist_system", "cartesian"),
            values.get("twist_components", {}),
        )
        _raise_if_cancelled(cancel_check)

    # ── Evaluate TPMS field ─────────────────────────────────────────────────
    t0 = perf_counter()
    custom_parameters = parse_custom_parameters(values.get("custom_parameters", ""))
    porous_custom_globals = _build_porous_custom_globals(
        values,
        real_x,
        real_y,
        real_z,
        lengths,
        x_grid.shape,
        custom_parameters,
    ) if mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"} else None
    threshold_cache: dict[float, float] = {}

    def threshold_for_density(density_pct: float) -> float:
        key = round(float(density_pct), 6)
        if key not in threshold_cache:
            threshold_cache[key] = find_density_threshold(field_values, mask, float(density_pct))
        return threshold_cache[key]

    if mode == "Custom Field":
        field_values = evaluate_custom_equation(
            values.get("custom_equation", ""),
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            custom_parameters,
        )

    elif values.get("custom_enabled") and mode != "Hybrid":
        field_values = evaluate_custom_equation(
            values.get("custom_equation", ""),
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            custom_parameters,
            extra_globals=porous_custom_globals if mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"} else None,
        )

    elif mode == "Auxetic":
        field_values = lattice_eval(values["tpms"], eval_x_grid, eval_y_grid, eval_z_grid)
    elif mode == "Voronoi Cell":
        field_values = voronoi_distance_field(
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            values.get("seed_count", 24),
            values.get("random_seed", 42),
        )
        visualization_field = field_values
        visualization_label = "Voronoi Metric"
    elif mode == "Stochastic Foam":
        field_values = stochastic_foam_field(
            x_grid.shape,
            values.get("foam_sigma", 1.6),
            values.get("random_seed", 42),
        )
        visualization_field = field_values
        visualization_label = "Foam Field"
    elif mode == "Advanced Voronoi":
        field_values, porous_label = _evaluate_porous_field(
            mode,
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            x_grid.shape,
            seed_count=int(values.get("seed_count", 24)),
            random_seed=int(values.get("random_seed", 42)),
            foam_sigma=float(values.get("foam_sigma", 1.6)),
            scale=float(values.get("cell", 1.0)),
            weight_scale=float(values.get("weight_scale", 0.35)),
            centroidal_iterations=int(values.get("centroidal_iterations", 2)),
            weighted_voronoi=bool(values.get("weighted_voronoi", True)),
            centroidal_voronoi=bool(values.get("centroidal_voronoi", True)),
        )
        visualization_field = field_values
        visualization_label = porous_label or mode
    elif mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}:
        field_values, thickness_field, signed_field_override, description, merge_equations = _build_sequential_merge(
            mode,
            values.get("structures", []),
            values.get("merge_regions", []),
            values.get("merge_axis", values.get("fusion_axis", "Z")),
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            mask,
        )
        visualization_field = thickness_field
        visualization_label = "Fusion Merge"

    elif mode == "Shift":
        shear = np.tan(np.radians(values["shift_angle"]))
        shift_axis = values.get("shift_axis", "Z")
        if shift_axis == "X":
            field_values = lattice_eval(values["tpms"], eval_x_grid, eval_y_grid + shear * eval_x_grid, eval_z_grid + shear * eval_x_grid)
        elif shift_axis == "Y":
            field_values = lattice_eval(values["tpms"], eval_x_grid + shear * eval_y_grid, eval_y_grid, eval_z_grid + shear * eval_y_grid)
        else:
            field_values = lattice_eval(values["tpms"], eval_x_grid + shear * eval_z_grid, eval_y_grid + shear * eval_z_grid, eval_z_grid)

    elif mode == "Hybrid":
        field_values, thickness_field, signed_field_override, description, merge_equations = _build_sequential_merge(
            mode,
            values.get("structures", []),
            values.get("merge_regions", []),
            values.get("merge_axis", values.get("blend_axis", "Z")),
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            mask,
        )
        visualization_field = thickness_field
        visualization_label = "Hybrid Merge"

    elif mode == "Hierarchic":
        ratio   = values["primary_cell"] / values["secondary_cell"]
        field_a = lattice_eval(values["tpms"], eval_x_grid, eval_y_grid, eval_z_grid)
        secondary_family = values.get("secondary_family", lattice_family)
        if secondary_family == "porous":
            field_b, porous_label = _evaluate_structure_field(
                {
                    "family": "porous",
                    "name": values["tpms_secondary"],
                    "scale": ratio,
                },
                eval_x_grid, eval_y_grid, eval_z_grid, eval_real_x, eval_real_y, eval_real_z, lengths,
            )
            visualization_label = porous_label or visualization_label
        else:
            field_b = _evaluate_family_field(secondary_family, values["tpms_secondary"], eval_x_grid * ratio, eval_y_grid * ratio, eval_z_grid * ratio)
        field_values = (1 - values["blend_ratio"]) * field_a + values["blend_ratio"] * (field_a * np.sign(field_b))

    else:
        field_values = lattice_eval(values["tpms"], eval_x_grid, eval_y_grid, eval_z_grid)

    # ── Compute thickness field ─────────────────────────────────────────────
    timings["field"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    t0 = perf_counter()
    if mode == "Gradient" and values.get("gradient_mode") == "cell_pitch":
        threshold       = threshold_for_density(values["cp_density"])
        thickness_field = threshold
        coord_map = _gradient_coordinates(
            values.get("gradient_coord_system", "cartesian"),
            real_x,
            real_y,
            object_real_z,
            lengths,
        )
        active_axes = [k.upper() for k in ["x", "y", "z"] if values.get(f"grad_{k}")]
        ax_desc = ", ".join(
            f"{k}[{values[f'{k.lower()}_start']:.0f}→{values[f'{k.lower()}_end']:.0f} cells]"
            for k in active_axes
        )
        description = f"ρ={values['cp_density']:.1f}% | {ax_desc}"

    elif mode == "Gradient":
        coord_map = _gradient_coordinates(
            values.get("gradient_coord_system", "cartesian"),
            real_x,
            real_y,
            object_real_z,
            lengths,
        )
        helical_enabled = bool(values.get("gradient_helical_enabled", False))
        helical_soft = bool(values.get("gradient_helical_soft", False))
        helical_softness = max(float(values.get("gradient_helical_softness", 1.1)), 0.1)
        turns = 1.0
        if helical_enabled:
            turns = max(float(values.get("gradient_helical_turns", 1.0)), 1e-6)
            cx = float(lengths[0]) / 2.0
            cy = float(lengths[1]) / 2.0
            z_norm = np.clip(object_real_z, 0.0, float(lengths[2])) / max(float(lengths[2]), 1e-9)
            azimuth = np.arctan2(real_y - cy, real_x - cx)
            # Unwrap azimuth relative to expected angle at each z to avoid branch-cut seam
            expected = z_norm * turns * 2.0 * np.pi
            diff = azimuth - (expected % (2.0 * np.pi) - np.pi)
            diff = np.arctan2(np.sin(diff), np.cos(diff))
            helix = (expected + diff) / (turns * 2.0 * np.pi)
            coord_map["z"] = ("Helical", helix)

        axes = []
        for axis_key in ["x", "y", "z"]:
            use_axis = values.get(f"grad_{axis_key}") or (helical_enabled and axis_key == "z")
            if use_axis:
                label, real_coord = coord_map[axis_key]
                axes.append((label, real_coord, values.get(f"{axis_key}_start", 20.0), values.get(f"{axis_key}_end", 80.0)))

        t_field    = np.zeros_like(field_values, dtype=float)
        desc_parts = []
        for label, coord, d_start, d_end in axes:
            th0 = threshold_for_density(d_start)
            th1 = threshold_for_density(d_end)
            cmin = float(np.min(coord))
            cmax = float(np.max(coord))
            norm = (coord - cmin) / max(cmax - cmin, 1e-9)
            if helical_enabled and helical_soft and label == "Helical":
                # Smooth the helical density contribution to avoid a hard seam
                # where the wrapped helical coordinate passes through the field.
                norm = gaussian_filter(norm.astype(np.float32, copy=False), sigma=helical_softness, mode="nearest")
                nmin = float(np.min(norm))
                nmax = float(np.max(norm))
                norm = (norm - nmin) / max(nmax - nmin, 1e-9)
            t_field += th0 + (th1 - th0) * norm
            desc_parts.append(f"{label}[{d_start:.1f}%\u2192{d_end:.1f}%]")

        if not axes:
            thickness_field = np.full_like(field_values, threshold_for_density(30.0), dtype=float)
            description = "Gradient (no axes)"
        else:
            thickness_field = t_field / len(axes)
            description = ", ".join(desc_parts)
        if helical_enabled:
            description = f"{description} | Helical turns={turns:.1f}"
            if helical_soft:
                description = f"{description} | Soft={helical_softness:.2f}"
        if sandwich_enabled:
            panel_mask = _outward_sandwich_signed_field(
                real_x,
                real_y,
                real_z,
                lengths,
                boundary_type if imported_geometry is None else "Cuboid",
                radius_value,
                sandwich_thickness,
            ) < 0.0
            panel_density = _sandwich_panel_density_pct(mode, values)
            panel_threshold = threshold_for_density(panel_density)
            thickness_field = np.where(panel_mask, panel_threshold, thickness_field)
        visualization_field = thickness_field

    elif mode == "Hybrid":
        pass
    elif mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}:
        threshold = threshold_for_density(values["density"])
        thickness_field = threshold
        description = f"rho={values['density']:.1f}%"
    elif mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}:
        pass

    else:
        threshold       = threshold_for_density(values["density"])
        thickness_field = threshold
        description     = f"t = {threshold:.4f}"

    if visualization_field is None:
        visualization_field = thickness_field
    if values.get("sandwich_enabled"):
        description = f"{description} | Sandwich={float(values.get('sandwich_thickness', 0.0)):.3g} mm"
    if values.get("twist_enabled"):
        description = f"{description} | Twist"
    if values.get("twist_after_generated"):
        description = f"{description} | Generated Twist"

    # ── Extract mesh and stats ──────────────────────────────────────────────
    timings["thickness"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    t0 = perf_counter()
    signed_field = signed_field_override if signed_field_override is not None else np.abs(field_values) - thickness_field
    signed_field = np.maximum(np.asarray(signed_field, dtype=np.float32), boundary_field)
    if values.get("sandwich_enabled"):
        sandwich_field = _outward_sandwich_signed_field(
            real_x,
            real_y,
            real_z,
            lengths,
            boundary_type if imported_geometry is None else "Cuboid",
            radius_value,
            sandwich_thickness,
        )
        signed_field = np.minimum(np.asarray(signed_field, dtype=np.float32), sandwich_field)
    vertices, faces = extract_solid_mesh(signed_field, real_x, real_y, real_z)
    if values.get("twist_after_generated"):
        vertices = _apply_twist_to_vertices(
            vertices,
            lengths,
            values.get("twist_system", "cartesian"),
            values.get("twist_components", {}),
        )
    timings["mesh_extract"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    t0 = perf_counter()
    stats = calculate_mesh_stats(
        field_values,
        thickness_field,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override=signed_field if signed_field_override is not None else None,
    )
    timings["stats"] = perf_counter() - t0
    timings["total"] = perf_counter() - t_total

    overlay_info = None
    debug_label = ""
    if mode in {"Hybrid", "Fusion", "Fusion Studio"} | FUSION_SEQUENTIAL_MODES:
        structures = values.get("structures", [])
        axis = str(values.get("merge_axis", values.get("fusion_axis", "Z"))).upper()
        overlay_info = {
            "mode": mode,
            "axis": axis,
            "boundaries": np.linspace(0.0, 1.0, len(structures) + 1)[1:-1].tolist() if len(structures) >= 2 else [],
            "structures": [
                {
                    "label": f"S{index + 1}",
                    "generator": str(structure.get("tpms", structure.get("name", f"Structure {index + 1}"))),
                }
                for index, structure in enumerate(structures)
            ],
        }
        debug_parts = [
            f"S{index + 1}={structure.get('tpms', structure.get('name', ''))}"
            for index, structure in enumerate(structures)
        ]
        debug_parts.append(f"Axis={axis}")
        debug_label = " | ".join(debug_parts)

    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=thickness_field,
        visualization_field=visualization_field,
        visualization_label=visualization_label,
        title=_build_title(mode, values),
        description=description,
        profile=timings,
        grid_min=(float(np.min(real_x)), float(np.min(real_y)), float(np.min(real_z))),
        grid_max=(float(np.max(real_x)), float(np.max(real_y)), float(np.max(real_z))),
        grid_shape=tuple(int(v) for v in field_values.shape),
        debug_label=debug_label,
        overlay_info=overlay_info,
    )


def _validate_sandwich_values(values: dict[str, Any]) -> None:
    if not values.get("sandwich_enabled"):
        return
    thickness = float(values.get("sandwich_thickness", 0.0))
    if thickness <= 0:
        raise ValueError("Sandwich panel thickness must be greater than 0.")
    if thickness > float(values.get("height", 0.0)):
        raise ValueError("Sandwich panel thickness cannot exceed sample height.")


def _validate_values(mode: str, values: dict[str, Any]) -> None:
    if _is_multibody_request(mode, values):
        for label, number in {
            "Sample Length": values["length"],
            "Sample Width": values["width"],
            "Sample Height": values["height"],
            "Mesh Density Points": values["mesh"],
        }.items():
            if number <= 0:
                raise ValueError(f"{label} must be greater than 0.")
        _validate_sandwich_values(values)

        # Advanced void-fill mode has no bodies list
        if values.get("advanced_mode"):
            for mat_key, mat_label in (("mat1", "Material 1"), ("mat2", "Material 2")):
                mat = values.get(mat_key, {})
                if float(mat.get("density", 30.0)) <= 0:
                    raise ValueError(f"{mat_label} density must be greater than 0.")
                if float(mat.get("cell", 2.0)) <= 0:
                    raise ValueError(f"{mat_label} cell size must be greater than 0.")
            return

        bodies = values.get("bodies", [])
        if len(bodies) < 1:
            raise ValueError("Multibody requires at least 1 body.")
        for index, body in enumerate(bodies, start=1):
            for axis_key in ("sx", "sy", "sz"):
                scale = float(body.get(axis_key, 0))
                if not 0 < scale <= 1.0:
                    raise ValueError(
                        f"Body {index} dimension ({axis_key.upper()}) exceeds the sample size. "
                        "Enter a value smaller than the sample dimension."
                    )
        return

    if mode in PLATE_MODES:
        positive_fields = {
            "Sample Length": values["length"],
            "Sample Width": values["width"],
            "Sample Height": values["height"],
            "Mesh Density Points": values["mesh"],
            "Plate Thickness": values["plate_thickness"],
        }
        for label, number in positive_fields.items():
            if number <= 0:
                raise ValueError(f"{label} must be greater than 0.")
        _validate_sandwich_values(values)
        if values.get("pattern_repeat_x", 1) < 1 or values.get("pattern_repeat_y", 1) < 1:
            raise ValueError("Pattern repeat counts must be at least 1.")
        if mode == "Waffle Slabs":
            if values["rib_width"] <= 0 or values["rib_depth"] <= 0:
                raise ValueError("Rib width and rib depth must be greater than 0.")
            if values["spacing_x"] <= values["rib_width"] or values["spacing_y"] <= values["rib_width"]:
                raise ValueError("Rib spacing must be greater than rib width.")
            if values["plate_thickness"] + values["rib_depth"] > values["height"]:
                raise ValueError("Top slab thickness plus rib depth must fit within sample height.")
        elif mode == "Folded Plate Structures":
            if values["fold_count"] < 1:
                raise ValueError("Fold count must be at least 1.")
            if values["fold_amplitude"] <= 0:
                raise ValueError("Fold amplitude must be greater than 0.")
        elif mode == "Shell Structures":
            if values["shell_rise"] <= 0:
                raise ValueError("Shell rise must be greater than 0.")
        return

    positive_fields = {
        "Sample Length":         values["length"],
        "Sample Width":          values["width"],
        "Sample Height":         values["height"],
        "Mesh Density Points":   values["mesh"],
    }

    if mode in ADVANCED_POROUS_MODES:
        for label, number in positive_fields.items():
            if number <= 0:
                raise ValueError(f"{label} must be greater than 0.")
        _validate_sandwich_values(values)
        if not 0 < values.get("density", 0) < 100:
            raise ValueError("Relative density must be between 0 and 100.")
        if values["boundary"] in {"Cylindrical", "Spherical"} and values["radius"] <= 0:
            raise ValueError("Radius must be greater than 0 for non-cuboid boundaries.")
        if mode == "Reaction-Diffusion":
            if values.get("du", 0) <= 0 or values.get("dv", 0) <= 0:
                raise ValueError("Diffusion coefficients must be greater than 0.")
            if values.get("time_step", 0) <= 0 or values.get("iteration_count", 0) <= 0:
                raise ValueError("Time step and iteration count must be greater than 0.")
        if mode == "Wang Tile":
            if values.get("tile_size", 0) <= 1 or values.get("grid_tile_count", 0) <= 1:
                raise ValueError("Tile size and grid tile count must be greater than 1.")
        if mode == "Stochastic Reconstruction":
            if values.get("target_pore_size", 0) <= 0 or values.get("iteration_count", 0) <= 0:
                raise ValueError("Target pore size and iteration count must be greater than 0.")
        if mode == "Spinodal / Cahn-Hilliard":
            if values.get("mobility", 0) <= 0 or values.get("epsilon", 0) <= 0:
                raise ValueError("Mobility and epsilon must be greater than 0.")
            if values.get("time_step", 0) <= 0 or values.get("iteration_count", 0) <= 0:
                raise ValueError("dt and iteration count must be greater than 0.")
        return

    if mode == "Anisotropic":
        positive_fields.update({
            "Unit Cell Size X": values["cell_x"],
            "Unit Cell Size Y": values["cell_y"],
            "Unit Cell Size Z": values["cell_z"],
        })
    elif mode == "Voronoi Cell":
        positive_fields["Feature Size"] = values["cell"]
        positive_fields["Seed Count"] = values["seed_count"]
    elif mode == "Advanced Voronoi":
        positive_fields["Feature Size"] = values["cell"]
        positive_fields["Seed Count"] = values["seed_count"]
        positive_fields["Centroidal Iterations"] = max(values.get("centroidal_iterations", 0), 0)
    elif mode == "Stochastic Foam":
        positive_fields["Feature Size"] = values["cell"]
        positive_fields["Smoothing Sigma"] = values["foam_sigma"]
    elif mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}:
        positive_fields["Unit Cell Size"] = values["cell"]
    elif mode == "Graded":
        for lbl, key in [
            ("X Start", "gr_xs"), ("X End", "gr_xe"),
            ("Y Start", "gr_ys"), ("Y End", "gr_ye"),
            ("Z Start", "gr_zs"), ("Z End", "gr_ze"),
        ]:
            positive_fields[lbl] = values[key]
    else:
        positive_fields["Unit Cell Size"] = values["cell"]

    for label, number in positive_fields.items():
        if number <= 0:
            raise ValueError(f"{label} must be greater than 0.")
    _validate_sandwich_values(values)

    # Density validation
    if mode == "Gradient" and values.get("gradient_mode") == "cell_pitch":
        if values.get("gradient_coord_system", "cartesian") != "cartesian":
            raise ValueError("Cell Pitch mode is only available in Cartesian coordinates.")
        active = any(values.get(f"grad_{k}") for k in ["x", "y", "z"])
        if not active:
            raise ValueError("Enable at least one gradient direction.")
        for axis_key in ["x", "y", "z"]:
            if values.get(f"grad_{axis_key}"):
                for d_label, d_key in [
                    (f"Start {axis_key.upper()} cell count", f"{axis_key}_start"),
                    (f"End {axis_key.upper()} cell count",   f"{axis_key}_end"),
                ]:
                    if values.get(d_key, 0) <= 0:
                        raise ValueError(f"{d_label} must be greater than 0.")
        if not 0 < values.get("cp_density", 0) < 100:
            raise ValueError("Relative Density must be between 0 and 100.")
    elif mode == "Gradient":
        active = False
        for axis_key in ["x", "y", "z"]:
            if values.get(f"grad_{axis_key}"):
                active = True
                for d_label, d_key in [
                    (f"Start {axis_key.upper()}", f"{axis_key}_start"),
                    (f"End {axis_key.upper()}",   f"{axis_key}_end"),
                ]:
                    if not 0 < values.get(d_key, 0) < 100:
                        raise ValueError(f"{d_label} density must be between 0 and 100.")
        if not active:
            raise ValueError("Enable at least one gradient direction.")
        if values.get("gradient_helical_soft") and values.get("gradient_helical_softness", 0) <= 0:
            raise ValueError("Helical softness must be greater than 0.")
    elif mode != "Hybrid":
        density = values.get("density", 0)
        if not 0 < density < 100:
            raise ValueError("Relative density must be between 0 and 100.")

    if values["boundary"] in {"Cylindrical", "Spherical"} and values["radius"] <= 0:
        raise ValueError("Radius must be greater than 0 for non-cuboid boundaries.")

    if mode == "Shift" and abs(values.get("shift_angle", 0)) >= 89.0:
        raise ValueError("Shift angle must stay below 89 degrees.")

    if mode == "Hierarchic":
        if values.get("secondary_cell", 0) <= 0:
            raise ValueError("Secondary Cell Size must be greater than 0.")
        if not 0 <= values.get("blend_ratio", 0) <= 1:
            raise ValueError("Blend Strength must be between 0 and 1.")

    if mode == "Hybrid":
        structures = values.get("structures", [])
        merge_regions = values.get("merge_regions", [])
        if len(structures) < 2:
            raise ValueError("Set at least 2 structures and click Apply.")
        if len(merge_regions) != len(structures) - 1:
            raise ValueError("Hybrid merge region count must be exactly N-1.")
        for i, r in enumerate(structures):
            cell = float(r.get("cell", values.get("cell", 0)))
            if cell <= 0:
                raise ValueError(f"Structure {i+1} cell must be greater than 0.")
            d = r.get("density", 0)
            if not 0 < d < 100:
                raise ValueError(f"Structure {i+1} density must be between 0 and 100.")
        for i, merge in enumerate(merge_regions, start=1):
            if not str(merge.get("method", "")).strip():
                raise ValueError(f"Merge Region {i} must define a merge method.")
    if mode == "Advanced Voronoi":
        if values.get("weight_scale", 0) < 0:
            raise ValueError("Weight Scale must be 0 or greater.")
    if mode == "Custom Field" and not values.get("custom_equation", "").strip():
        raise ValueError("Enter a custom equation first.")
    if mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}:
        structures = values.get("structures", [])
        merge_regions = values.get("merge_regions", [])
        if len(structures) < 2:
            raise ValueError("Fusion requires at least 2 structures.")
        if len(merge_regions) != len(structures) - 1:
            raise ValueError("Fusion merge region count must be exactly N-1.")
        for i, structure in enumerate(structures, start=1):
            if not 0 < float(structure.get("density", 30)) < 100:
                raise ValueError(f"Structure {i} density must be between 0 and 100.")


def _build_title(mode: str, values: dict[str, Any]) -> str:
    tpms = values.get("tpms", "")
    if mode in ADVANCED_POROUS_MODES:
        return mode
    if mode in {"Multibody", "Standard", "Advanced"}:
        return mode
    if mode == "Waffle Slabs":
        return "Waffle Slab"
    if mode == "Folded Plate Structures":
        return f"Folded Plate | {int(round(values.get('fold_count', 1)))} folds"
    if mode == "Shell Structures":
        return f"Shell | {values.get('shell_type', 'Dome')}"
    if mode == "Hybrid":
        structures = values.get("structures", [])
        names = [str(structure.get("name", structure.get("tpms", ""))).strip() for structure in structures]
        return (" + ".join([name for name in names if name]) if names else "Custom") + " | Hybrid"
    if mode == "Hierarchic":
        return f"{tpms} + {values['tpms_secondary']} ({values.get('secondary_family', 'tpms')}) | Hierarchic"
    if mode == "Voronoi Cell":
        return "Voronoi Cell"
    if mode == "Advanced Voronoi":
        return "Advanced Voronoi"
    if mode == "Stochastic Foam":
        return "Stochastic Foam"
    if mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}:
        structures = values.get("structures", [])
        if structures:
            names = [str(structure.get("name", structure.get("tpms", ""))).strip() for structure in structures]
            return " + ".join([name for name in names if name]) + f" | {mode}"
        return mode
    if mode == "Shift":
        return f"{tpms} | Shift {values['shift_angle']:.1f}\u00b0"
    if mode == "Auxetic":
        return f"{tpms} | Auxetic"
    if mode == "Anisotropic":
        return f"{tpms} | Anisotropic"
    if mode == "Graded":
        return f"{tpms} | Cell Size Grading"
    if mode == "Gradient":
        return f"{tpms} | Gradient"
    if mode == "Custom Field":
        return values.get("custom_name", "Custom Field")
    return tpms
