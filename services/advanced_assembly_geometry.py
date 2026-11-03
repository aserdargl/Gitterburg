"""Place independently sized Assembly parts in physical XYZ space."""

from __future__ import annotations

from typing import Any

from services.advanced_assembly_constants import (
    ADVANCED_ASSEMBLY_PHYSICAL_KEY,
    ASSEMBLY_PARTS_KEY,
    ASSEMBLY_PARTS_PLACED_KEY,
)
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
)

_SIZE_KEYS = (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)
_CENTER_KEYS = (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)
_AXIS_INDICES = {"X": 0, "Y": 1, "Z": 2}
_DIRECTION_AXES = {
    "Right": (0, 1), "Left": (0, -1),
    "Front": (1, 1), "Back": (1, -1),
    "Above": (2, 1), "Below": (2, -1),
}


def apply_assembly_stack(values: dict[str, Any]) -> dict[str, Any]:
    """Stack parts along the chosen attachment axis without resizing them."""
    if not values.get(ADVANCED_ASSEMBLY_PHYSICAL_KEY):
        return values
    structures = list(values.get("structures", ()))
    axis = _AXIS_INDICES.get(str(values.get("merge_axis", "Z")).upper(), 2)
    sizes = [tuple(float(item[key]) for key in _SIZE_KEYS) for item in structures]
    if not sizes or any(size <= 0 for part in sizes for size in part):
        raise ValueError("Assembly part X/Y/Z dimensions must be greater than 0 mm.")
    spans = [max(part[index] for part in sizes) for index in range(3)]
    position = 0.0
    placed = []
    for structure, size in zip(structures, sizes):
        center = [span * 0.5 for span in spans]
        center[axis] = position + size[axis] * 0.5
        placed.append({**structure, **dict(zip(_CENTER_KEYS, center))})
        position += size[axis]
    result = dict(values)
    result["structures"] = placed
    result["boundary"] = "Cuboid"
    return result


def apply_attached_assembly_parts(values: dict[str, Any]) -> dict[str, Any]:
    """Place each independent part against the selected earlier part's face."""
    parts = values.get(ASSEMBLY_PARTS_KEY) or []
    if not parts or values.get(ASSEMBLY_PARTS_PLACED_KEY):
        return values
    if values.get("boundary", "Cuboid") != "Cuboid":
        raise ValueError("Assembly face attachments require a Cuboid base boundary.")
    size = tuple(float(values[key]) for key in ("length", "width", "height"))
    if any(value <= 0 for value in size):
        raise ValueError("Base sample dimensions must be greater than 0 mm.")
    structures = _base_region_volumes(values, size)
    anchors = [(tuple(value * 0.5 for value in size), size)]
    for index, part in enumerate(parts, start=1):
        part_size = tuple(float(part[key]) for key in _SIZE_KEYS)
        parent = int(part.get("attach_to", 0))
        direction = str(part.get("direction", "Right"))
        if any(value <= 0 for value in part_size):
            raise ValueError(f"Part {index} dimensions must be greater than 0 mm.")
        if parent < 0 or parent >= len(anchors) or direction not in _DIRECTION_AXES:
            raise ValueError(f"Part {index} has an invalid attachment target or direction.")
        center = _attached_center(anchors[parent], part_size, direction)
        structures.append({**part, **dict(zip(_CENTER_KEYS, center))})
        anchors.append((center, part_size))
    result = dict(values)
    result["structures"] = structures
    result["merge_regions"] = [*values.get("merge_regions", []), *(
        {"method": "smoothstep", "parameters": {}} for _ in parts
    )]
    result.update({CORE_LAYER_ENABLED_KEY: True, CORE_LAYER_COORDINATES_ENABLED_KEY: True,
                   ASSEMBLY_PARTS_PLACED_KEY: True, "boundary": "Cuboid"})
    return result


def _base_region_volumes(values: dict[str, Any], size: tuple[float, float, float]) -> list[dict[str, Any]]:
    originals = list(values.get("structures", []))
    if not originals:
        raise ValueError("Assembly requires a base structure before adding parts.")
    axis = _AXIS_INDICES.get(str(values.get("merge_axis", "Z")).upper(), 2)
    boundaries = [0.0, *(float(item.get("boundary_position", (index + 1) / len(originals)))
                         for index, item in enumerate(values.get("merge_regions", []))), 1.0]
    if len(boundaries) != len(originals) + 1 or any(right <= left for left, right in zip(boundaries, boundaries[1:])):
        raise ValueError("Base Hybrid region boundaries must increase from 0 to 1.")
    placed = []
    for original, left, right in zip(originals, boundaries, boundaries[1:]):
        part_size = list(size)
        center = [value * 0.5 for value in size]
        part_size[axis] = size[axis] * (right - left)
        center[axis] = size[axis] * (left + right) * 0.5
        placed.append({**original, **dict(zip(_SIZE_KEYS, part_size)), **dict(zip(_CENTER_KEYS, center))})
    return placed


def _attached_center(parent, size: tuple[float, float, float], direction: str) -> tuple[float, float, float]:
    parent_center, parent_size = parent
    axis, sign = _DIRECTION_AXES[direction]
    center = list(parent_center)
    center[axis] += sign * (parent_size[axis] + size[axis]) * 0.5
    return tuple(center)
