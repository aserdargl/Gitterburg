from __future__ import annotations

import logging
from threading import local

import numpy as np
from scipy.ndimage import distance_transform_edt

_log = logging.getLogger(__name__)
_generation_context = local()

from core.analysis import extract_solid_mesh
from services.model_value_validator import (
    normalized_boundary_layer_sides as _normalized_boundary_layer_sides,
)
from services.model_service_constants import (
    WALL_LAYERS_EFFECTIVE_THICKNESS_PERCENTILE,
    WALL_LAYERS_MIN_GRID_STEP_SCALE,
)
from typing import Any


def _raise_if_cancelled(cancel_check: Any | None) -> None:
    if cancel_check is not None and bool(cancel_check()):
        from services.model_service_fields import GenerationCancelledError
        from services.worker_messages import GENERATION_CANCELLED_MESSAGE

        raise GenerationCancelledError(GENERATION_CANCELLED_MESSAGE)

def _boundary_layer_padding(
    values: dict[str, Any],
    boundary_type: str,
) -> tuple[float, float, float, float, float, float]:
    if not bool(values.get("boundary_layers_enabled")):
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    if str(values.get("boundary_layer_direction", "Outward")).lower() != "outward":
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    thickness = max(float(values.get("boundary_layer_thickness", 0.0) or 0.0), 0.0)
    if thickness <= 0.0:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    boundary_type = str(boundary_type or "Cuboid")
    sides = _normalized_boundary_layer_sides(values, boundary_type)
    if boundary_type == "Spherical":
        return (thickness, thickness, thickness, thickness, thickness, thickness) if sides["sphere"] else (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    if boundary_type == "Cylindrical":
        radial = bool(sides["radial"])
        return (
            thickness if radial else 0.0,
            thickness if radial else 0.0,
            thickness if radial else 0.0,
            thickness if radial else 0.0,
            thickness if sides.get("zmin", False) else 0.0,
            thickness if sides.get("zmax", False) else 0.0,
        )
    return (
        thickness if sides.get("xmin", False) else 0.0,
        thickness if sides.get("xmax", False) else 0.0,
        thickness if sides.get("ymin", False) else 0.0,
        thickness if sides.get("ymax", False) else 0.0,
        thickness if sides.get("zmin", False) else 0.0,
        thickness if sides.get("zmax", False) else 0.0,
    )

def _box_layer_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    mins: tuple[float, float, float],
    maxs: tuple[float, float, float],
) -> np.ndarray:
    return np.maximum.reduce([
        float(mins[0]) - real_x,
        real_x - float(maxs[0]),
        float(mins[1]) - real_y,
        real_y - float(maxs[1]),
        float(mins[2]) - real_z,
        real_z - float(maxs[2]),
    ]).astype(np.float32, copy=False)

def _capped_cylinder_field(
    radial: np.ndarray,
    real_z: np.ndarray,
    radius: float,
    z_min: float,
    z_max: float,
) -> np.ndarray:
    if z_min > z_max or radius <= 0.0:
        return np.ones_like(real_z, dtype=np.float32)
    return np.maximum.reduce([
        radial - float(radius),
        float(z_min) - real_z,
        real_z - float(z_max),
    ]).astype(np.float32, copy=False)

def _boundary_layers_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
    values: dict[str, Any],
) -> np.ndarray | None:
    if not bool(values.get("boundary_layers_enabled")):
        return None
    thickness = max(float(values.get("boundary_layer_thickness", 0.0) or 0.0), 0.0)
    if thickness <= 0.0:
        return None
    outward = str(values.get("boundary_layer_direction", "Outward")).lower() == "outward"
    lx, ly, lz = (float(lengths[0]), float(lengths[1]), float(lengths[2]))
    boundary_type = str(boundary_type or "Cuboid")
    sides = _normalized_boundary_layer_sides(values, boundary_type)

    if boundary_type == "Spherical":
        if not sides["sphere"]:
            return None
        cx, cy, cz = lx * 0.5, ly * 0.5, lz * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(lx, ly, lz) * 0.5
        inner = radius if outward else max(radius - thickness, 0.0)
        outer = radius + thickness if outward else radius
        radial = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2)
        return np.maximum(inner - radial, radial - outer).astype(np.float32, copy=False)

    if boundary_type == "Cylindrical":
        cx, cy = lx * 0.5, ly * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(lx, ly) * 0.5
        radial = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2)
        original = _capped_cylinder_field(radial, real_z, radius, 0.0, lz)
        if outward:
            expanded = _capped_cylinder_field(
                radial,
                real_z,
                radius + (thickness if sides["radial"] else 0.0),
                -thickness if sides["zmin"] else 0.0,
                lz + thickness if sides["zmax"] else lz,
            )
            return np.maximum(expanded, -original).astype(np.float32, copy=False)
        inner = _capped_cylinder_field(
            radial,
            real_z,
            max(radius - (thickness if sides["radial"] else 0.0), 0.0),
            thickness if sides["zmin"] else 0.0,
            lz - thickness if sides["zmax"] else lz,
        )
        return np.maximum(original, -inner).astype(np.float32, copy=False)

    original = _box_layer_field(real_x, real_y, real_z, (0.0, 0.0, 0.0), (lx, ly, lz))
    if outward:
        expanded = _box_layer_field(
            real_x,
            real_y,
            real_z,
            (
                -thickness if sides["xmin"] else 0.0,
                -thickness if sides["ymin"] else 0.0,
                -thickness if sides["zmin"] else 0.0,
            ),
            (
                lx + thickness if sides["xmax"] else lx,
                ly + thickness if sides["ymax"] else ly,
                lz + thickness if sides["zmax"] else lz,
            ),
        )
        return np.maximum(expanded, -original).astype(np.float32, copy=False)
    inner = _box_layer_field(
        real_x,
        real_y,
        real_z,
        (
            thickness if sides["xmin"] else 0.0,
            thickness if sides["ymin"] else 0.0,
            thickness if sides["zmin"] else 0.0,
        ),
        (
            lx - thickness if sides["xmax"] else lx,
            ly - thickness if sides["ymax"] else ly,
            lz - thickness if sides["zmax"] else lz,
        ),
    )
    return np.maximum(original, -inner).astype(np.float32, copy=False)

def _regular_axis_values(grid: np.ndarray, axis: int) -> np.ndarray | None:
    if grid.ndim != 3 or grid.shape[axis] < 2:
        return None
    if axis == 0:
        values = grid[:, 0, 0]
    elif axis == 1:
        values = grid[0, :, 0]
    else:
        values = grid[0, 0, :]
    values = np.asarray(values, dtype=np.float32)
    if not np.all(np.isfinite(values)) or np.any(np.diff(values) <= 0.0):
        return None
    return values

def _physical_thickness_threshold(
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    thickness_mm: float,
) -> float:
    target = max(float(thickness_mm), 0.0)
    if target <= 0.0:
        return 0.0

    x_axis = _regular_axis_values(real_x, 0)
    y_axis = _regular_axis_values(real_y, 1)
    z_axis = _regular_axis_values(real_z, 2)
    if x_axis is None or y_axis is None or z_axis is None:
        return target

    values = np.asarray(field_values, dtype=np.float32)
    try:
        gx, gy, gz = np.gradient(values, x_axis, y_axis, z_axis, edge_order=1)
    except Exception:
        _log.debug("Could not estimate physical thickness gradient", exc_info=True)
        return target

    grad_mag = np.sqrt(gx * gx + gy * gy + gz * gz).astype(np.float32, copy=False)
    valid = np.asarray(mask, dtype=bool) & np.isfinite(values) & np.isfinite(grad_mag) & (grad_mag > 1e-9)
    if not np.any(valid):
        return target

    abs_valid_values = np.abs(values[valid])
    near_limit = float(np.percentile(abs_valid_values, 20.0)) if abs_valid_values.size else 0.0
    near_surface = valid & (np.abs(values) <= max(near_limit, 1e-6))
    samples = grad_mag[near_surface]
    if samples.size < 16:
        samples = grad_mag[valid]
    if samples.size == 0:
        return target

    robust_gradient = float(np.median(samples))
    if not np.isfinite(robust_gradient) or robust_gradient <= 0.0:
        return target
    return target * robust_gradient * 0.5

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
    from services.model_service_fields import _footprint_boundary_field

    footprint = _footprint_boundary_field(
        real_x,
        real_y,
        lengths,
        boundary_type,
        radius_value,
    )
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

def _grid_sampling(real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> tuple[float, float, float]:
    def _step(values: np.ndarray) -> float:
        unique = np.unique(np.asarray(values, dtype=np.float64))
        if unique.size < 2:
            return 1.0
        diffs = np.diff(unique)
        diffs = diffs[np.abs(diffs) > 1e-12]
        return float(np.median(np.abs(diffs))) if diffs.size else 1.0

    return (
        _step(real_x[:, 0, 0]),
        _step(real_y[0, :, 0]),
        _step(real_z[0, 0, :]),
    )

def _mask_signed_distance(mask: np.ndarray, sampling: tuple[float, float, float]) -> np.ndarray:
    inside = distance_transform_edt(mask, sampling=sampling)
    outside = distance_transform_edt(~mask, sampling=sampling)
    return (outside - inside).astype(np.float32, copy=False)

def _wall_layer_meshes_from_signed_field(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
    cancel_check: Any | None = None,
) -> tuple[np.ndarray, dict[str, dict[str, np.ndarray]] | None]:
    if not bool(values.get("wall_layers_enabled")):
        return signed_field, None

    outer_thickness = max(float(values.get("wall_outer_thickness", 0.0) or 0.0), 0.0)
    inner_thickness = max(float(values.get("wall_inner_thickness", 0.0) or 0.0), 0.0)
    fill_void = bool(values.get("wall_fill_void_material"))
    if outer_thickness <= 0.0:
        return signed_field, None

    solid_mask = np.asarray(signed_field <= 0.0)
    if not np.any(solid_mask):
        return signed_field, None

    sampling = _grid_sampling(real_x, real_y, real_z)
    min_step = max(min(sampling), 1e-9)
    effective_outer = max(outer_thickness, min_step * WALL_LAYERS_MIN_GRID_STEP_SCALE)
    inside_distance = distance_transform_edt(solid_mask, sampling=sampling)
    values["wall_total_thickness_mm"] = _mask_effective_thickness(inside_distance, solid_mask)
    effective_inner = _wall_inner_thickness(inner_thickness, values, effective_outer)

    outer_mask = solid_mask & (inside_distance <= effective_outer)
    core_mask = (
        solid_mask
        & (inside_distance > effective_outer)
        & (inside_distance <= effective_outer + effective_inner)
        if fill_void and effective_inner > 0.0
        else np.zeros_like(solid_mask, dtype=bool)
    )
    combined_mask = outer_mask | core_mask
    if not np.any(combined_mask):
        return signed_field, None

    parts: dict[str, dict[str, np.ndarray]] = {}
    for key, part_mask in (("outer", outer_mask), ("core", core_mask)):
        _raise_if_cancelled(cancel_check)
        if not np.any(part_mask):
            continue
        part_signed = _mask_signed_distance(part_mask, sampling)
        try:
            vertices, faces = extract_solid_mesh(part_signed, real_x, real_y, real_z)
        except Exception:
            continue
        if len(faces):
            parts[key] = {
                "vertices": np.asarray(vertices, dtype=np.float32),
                "faces": np.asarray(faces, dtype=np.int32),
            }

    if not parts:
        return signed_field, None

    return _mask_signed_distance(combined_mask, sampling), parts

def _mask_effective_thickness(inside_distance: np.ndarray, solid_mask: np.ndarray) -> float:
    distances = np.asarray(inside_distance[solid_mask], dtype=np.float64)
    if distances.size == 0:
        return 0.0
    half_thickness = float(np.percentile(distances, WALL_LAYERS_EFFECTIVE_THICKNESS_PERCENTILE))
    return max(half_thickness * 2.0, 0.0)

def _wall_inner_thickness(inner: float, values: dict[str, Any], outer: float) -> float:
    total = float(values.get("wall_total_thickness_mm", 0.0) or 0.0)
    if total <= 0.0:
        return inner
    return min(inner, max(total - outer, 0.0))

def _apply_sandwich_panels(
    signed_field: np.ndarray,
    boundary_field: np.ndarray,
    real_z: np.ndarray,
    sample_height: float,
    panel_thickness: float,
) -> np.ndarray:
    from services.model_service_fields import _sandwich_signed_field

    sandwich_field = _sandwich_signed_field(real_z, sample_height, panel_thickness)
    combined = np.minimum(np.asarray(signed_field, dtype=np.float32), sandwich_field)
    return np.maximum(combined, boundary_field)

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
