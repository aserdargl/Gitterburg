"""Create axis-aligned Region Studio regions beside existing geometry."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

import numpy as np

from services.region_attachment_constants import (
    ATTACHMENT_AXIS_AND_SIGN,
    ATTACHMENT_GAP,
    ATTACHMENT_MAX_DISTANCE_MM,
    ATTACHMENT_MAX_LENGTH_MM,
    ATTACHMENT_MIN_DISTANCE_MM,
    ATTACHMENT_MIN_LENGTH_MM,
    ATTACHMENT_OVERLAP,
    ATTACHMENT_OVERLAP_LIMIT_RATIO,
    ATTACHMENT_PLACEMENTS,
    ATTACHMENT_STRUCTURED_MESH_CELL_RATIO,
    ATTACHMENT_TOUCH,
)
from services.region_attachment_request import RegionAttachmentRequest
from services.region_attachment_spec import RegionAttachmentSpec
from services.region_geometry_loader import region_geometry_bounds
from services.region_geometry_spec import axis_box_geometry
from services.region_project_domain import RegionProject, RegionRecipe, TransitionRecipe
from services.result import Result


def attach_region(project: RegionProject, parent_index: int, request: RegionAttachmentRequest) -> Result[RegionRecipe]:
    """Append a valid generated region or return a non-mutating failure."""
    error = _attachment_error(project, parent_index, request)
    if error is not None:
        return Result.fail(error)
    parent = project.regions[parent_index]
    bounds = _attachment_bounds(parent, request)
    child = _attached_recipe(project, parent, request, bounds)
    project.regions.append(child)
    _append_transition(project, parent, child, request)
    return Result.ok(child)


def _attachment_error(project, index, request) -> str | None:
    if index < 0 or index >= len(project.regions):
        return "Attachment parent region is unavailable."
    error = _request_error(request)
    if error is not None:
        return error
    base_min, base_max = region_geometry_bounds(project.regions[index])
    return _overlap_error(base_max - base_min, np.asarray(request.lengths), request)


def _attachment_bounds(parent, request) -> tuple[np.ndarray, np.ndarray]:
    base_min, base_max = region_geometry_bounds(parent)
    lengths = np.asarray(request.lengths, dtype=float)
    return _positioned_bounds(base_min, base_max, lengths, request)


def _request_error(request: RegionAttachmentRequest) -> str | None:
    if request.direction not in ATTACHMENT_AXIS_AND_SIGN:
        return "Select a supported attachment direction."
    if request.placement not in ATTACHMENT_PLACEMENTS:
        return "Select a supported attachment placement."
    if len(request.lengths) != 3 or min(request.lengths) < ATTACHMENT_MIN_LENGTH_MM:
        return "Attachment dimensions are below the supported minimum."
    if max(request.lengths) > ATTACHMENT_MAX_LENGTH_MM:
        return "Attachment dimensions exceed the supported maximum."
    if request.distance > ATTACHMENT_MAX_DISTANCE_MM:
        return "Attachment distance exceeds the supported maximum."
    return _distance_error(request)


def _distance_error(request) -> str | None:
    if request.placement == ATTACHMENT_TOUCH:
        return None
    if request.distance < ATTACHMENT_MIN_DISTANCE_MM:
        return "Gap and overlap distance must be greater than zero."
    return None


def _overlap_error(base_size, child_size, request) -> str | None:
    if request.placement != ATTACHMENT_OVERLAP:
        return None
    axis, _ = ATTACHMENT_AXIS_AND_SIGN[request.direction]
    limit = min(base_size[axis], child_size[axis]) * ATTACHMENT_OVERLAP_LIMIT_RATIO
    if request.distance > limit:
        return "Overlap must remain smaller than both joined dimensions."
    return None


def _positioned_bounds(base_min, base_max, lengths, request):
    center = (base_min + base_max) * 0.5
    child_min, child_max = center - lengths * 0.5, center + lengths * 0.5
    axis, sign = ATTACHMENT_AXIS_AND_SIGN[request.direction]
    offset = _signed_distance(request)
    _position_axis(child_min, child_max, base_min, base_max, lengths, axis, sign, offset)
    return child_min, child_max


def _position_axis(child_min, child_max, base_min, base_max, lengths, axis, sign, offset) -> None:
    if sign > 0:
        child_min[axis] = base_max[axis] + offset
        child_max[axis] = child_min[axis] + lengths[axis]
        return
    child_max[axis] = base_min[axis] - offset
    child_min[axis] = child_max[axis] - lengths[axis]


def _signed_distance(request: RegionAttachmentRequest) -> float:
    if request.placement == ATTACHMENT_OVERLAP:
        return -float(request.distance)
    return float(request.distance) if request.placement == ATTACHMENT_GAP else 0.0


def _attached_recipe(project, parent, request, bounds) -> RegionRecipe:
    name = _next_region_name(project)
    attachment = RegionAttachmentSpec(parent.name, request.direction, request.placement, request.distance)
    _ensure_parent_phase_origin(parent)
    return replace(
        parent, name=name, input="", input_unit_scale=1.0, color=None, transparent=False, hidden=False,
        invisibility=0, mesh=_attachment_mesh(parent), parameters=deepcopy(parent.parameters),
        geometry=axis_box_geometry(*bounds), attachment=attachment,
        phase_origin_mm=tuple(float(value) for value in bounds[0]),
    )


def _attachment_mesh(parent: RegionRecipe) -> float:
    if str(parent.family).lower() == "solid":
        return float(parent.mesh)
    safe_spacing = float(parent.cell) * ATTACHMENT_STRUCTURED_MESH_CELL_RATIO
    return min(float(parent.mesh), safe_spacing)


def _ensure_parent_phase_origin(parent: RegionRecipe) -> None:
    if parent.phase_origin_mm is not None:
        return
    bounds_min, _ = region_geometry_bounds(parent)
    parent.phase_origin_mm = tuple(float(value) for value in bounds_min)


def _next_region_name(project: RegionProject) -> str:
    names = {recipe.name for recipe in project.regions}
    index = len(names) + 1
    while f"R{index}" in names:
        index += 1
    return f"R{index}"


def _append_transition(project, parent, child, request) -> None:
    if request.placement == ATTACHMENT_GAP:
        return
    tolerance = max(float(project.contact_tolerance), float(request.distance))
    project.transitions.append(TransitionRecipe(parent.name, child.name, contact_tolerance=tolerance))
