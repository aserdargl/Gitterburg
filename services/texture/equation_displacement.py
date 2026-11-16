"""Safe equation-driven normal displacement for selected mesh faces."""

from __future__ import annotations

import re

import numpy as np

from core.libraries import evaluate_custom_equation
from services.result import Result
from services.texture.face_selection import valid_face_indices
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.displacement import _surface_normals


def apply_equation_displacement(
    mesh,
    selected_ids: set[int],
    expression: str,
    amplitude_mm: float,
    wavelength_mm: float,
    direction: str,
) -> Result[object]:
    """Displace selected vertices along their normals using a safe U,V equation."""
    validation = _validate_inputs(mesh, selected_ids, expression, amplitude_mm, wavelength_mm, direction)
    if not validation.is_success:
        return Result.fail(str(validation.error))
    try:
        return Result.ok(_displaced_mesh(mesh, validation.value, expression, amplitude_mm, wavelength_mm, direction))
    except (ValueError, TypeError, FloatingPointError) as error:
        return Result.fail(str(error))


def _validate_inputs(mesh, selected_ids, expression, amplitude_mm, wavelength_mm, direction) -> Result[set[int]]:
    """Validate equation displacement inputs and return stable selected ids."""
    selected = valid_face_indices(mesh, selected_ids)
    if not selected:
        return Result.fail("Select at least one valid surface face.")
    if not str(expression or "").strip():
        return Result.fail("Texture equation is empty.")
    if not np.isfinite((amplitude_mm, wavelength_mm)).all() or float(amplitude_mm) < 0.0 or float(wavelength_mm) <= 0.0:
        return Result.fail("Amplitude must be non-negative and wavelength must be positive.")
    if direction not in {"Raised", "Engraved", "Both"}:
        return Result.fail(f"Unsupported texture direction: {direction}")
    return Result.ok(selected)


def _displaced_mesh(mesh, selected, expression, amplitude, wavelength, direction):
    """Build the displaced mesh after validation succeeds."""
    output = mesh.copy(deep=True)
    vertex_ids = _selected_vertex_ids(output, selected)
    if not len(vertex_ids):
        raise ValueError("Selected surface needs subdivision before equation displacement.")
    coordinates = np.asarray(output.points[vertex_ids], dtype=float)
    u_values, v_values = _surface_coordinates(output, selected, coordinates)
    heights = _equation_heights(expression, u_values, v_values, wavelength, direction)
    normals = _surface_normals(output, selected)[vertex_ids]
    points = np.asarray(output.points, dtype=float).copy()
    points[vertex_ids] = coordinates + normals * (heights * float(amplitude))[:, None]
    output.points = points
    output.compute_normals(cell_normals=False, point_normals=True, inplace=True)
    return output


def _selected_vertex_ids(mesh, selected: set[int]) -> np.ndarray:
    """Return movable selected points without changing the patch boundary."""
    return selected_vertex_weights(mesh, selected, 1, allow_boundary_fallback=True)[0]


def _surface_coordinates(mesh, selected: set[int], points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Project selected points onto a stable local tangent frame."""
    selected_mesh = mesh.extract_cells(sorted(selected)).extract_surface(algorithm="dataset_surface").triangulate()
    normal = np.asarray(selected_mesh.face_normals, dtype=float).mean(axis=0)
    normal /= _safe_length(normal)
    reference = np.array((0.0, 0.0, 1.0)) if abs(normal[2]) < 0.9 else np.array((1.0, 0.0, 0.0))
    axis_u = np.cross(reference, normal)
    axis_u /= _safe_length(axis_u)
    centered = points - np.asarray(selected_mesh.center, dtype=float)
    return centered @ axis_u, centered @ np.cross(normal, axis_u)


def _safe_length(vector: np.ndarray) -> float:
    """Return a finite vector length or reject a degenerate surface frame."""
    length = float(np.linalg.norm(vector))
    if not np.isfinite(length) or length <= np.finfo(float).eps:
        raise ValueError("Selected faces do not define a stable surface direction.")
    return length


def _equation_heights(expression, u_values, v_values, wavelength, direction) -> np.ndarray:
    """Evaluate and normalize one safe local-surface height equation."""
    translated = re.sub(r"\bU\b", "X", expression, flags=re.IGNORECASE)
    translated = re.sub(r"\bV\b", "Y", translated, flags=re.IGNORECASE)
    values = evaluate_custom_equation(translated, u_values, v_values, np.zeros_like(u_values), {"L": float(wavelength)})
    values = np.broadcast_to(values, u_values.shape).astype(float, copy=False)
    if not np.all(np.isfinite(values)):
        raise ValueError("Texture equation produced non-finite values.")
    normalized = _normalized_values(values)
    return _directed_values(normalized, direction)


def _normalized_values(values: np.ndarray) -> np.ndarray:
    """Normalize equation output to the signed unit interval."""
    maximum = float(np.max(np.abs(values))) if values.size else 0.0
    return values / maximum if maximum > np.finfo(float).eps else np.zeros_like(values)


def _directed_values(values: np.ndarray, direction: str) -> np.ndarray:
    """Map signed equation output to raised, engraved, or balanced motion."""
    if direction == "Raised":
        return (values + 1.0) * 0.5
    if direction == "Engraved":
        return -(values + 1.0) * 0.5
    return values
