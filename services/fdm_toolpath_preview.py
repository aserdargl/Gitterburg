"""Read the deposited toolpaths and layer heights from a sliced OrcaSlicer file."""

from __future__ import annotations

from array import array
from collections.abc import Iterable
from dataclasses import dataclass
from io import TextIOWrapper
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np

from services.gcode_fdm_importer import GCodeExtrusionReader
from services.task_cancellation import raise_if_task_cancelled

WALLS = "Walls"
INFILL = "Infill"
SUPPORT = "Support"
OTHER = "Other"

_LAYER_COMMENTS = {"LAYER_CHANGE", "CHANGE_LAYER"}
_HEIGHT_COMMENTS = {"Z", "Z_HEIGHT"}
_FEATURE_COMMENTS = {"TYPE", "FEATURE"}
_PLATE_GCODE = re.compile(r"Metadata/plate_\d+\.gcode", re.IGNORECASE)


@dataclass(frozen=True)
class ToolpathLayer:
    height: float
    paths: dict[str, np.ndarray]


@dataclass(frozen=True)
class ToolpathPreview:
    layers: tuple[ToolpathLayer, ...]
    bounds: tuple[float, float, float, float]


def load_toolpath_preview(path: Path, cancel_check=None) -> ToolpathPreview:
    """Open the exact print file, including the plate embedded in sliced 3MF."""
    raise_if_task_cancelled(cancel_check)
    if path.name.lower().endswith(".gcode.3mf"):
        with ZipFile(path) as package:
            plates = [member for member in package.infolist() if _PLATE_GCODE.fullmatch(member.filename)]
            if len(plates) != 1:
                raise ValueError("Expected one G-code plate in the sliced 3MF file.")
            with package.open(plates[0]) as raw, TextIOWrapper(raw, encoding="utf-8", errors="replace") as stream:
                return _read_toolpaths(stream, cancel_check)
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        return _read_toolpaths(stream, cancel_check)


def _read_toolpaths(lines: Iterable[str], cancel_check) -> ToolpathPreview:
    reader = GCodeExtrusionReader()
    layers = []
    paths: dict[str, array] = {}
    height = None
    explicit_layers = False
    role = OTHER
    for index, line in enumerate(lines):
        if index % 2048 == 0:
            raise_if_task_cancelled(cancel_check)
        if line.startswith(";"):
            key, _, value = line[1:].strip().partition(":")
            if key in _LAYER_COMMENTS:
                if explicit_layers:
                    _finish_layer(layers, paths, height)
                else:
                    layers.clear()  # Drop the nozzle priming before the first marked layer.
                    explicit_layers = True
                paths = {}
                height = None
            elif key in _HEIGHT_COMMENTS and explicit_layers:
                height = _read_height(value, height)
            elif key in _FEATURE_COMMENTS:
                role = _path_role(value.strip().casefold())
            continue
        for segment in reader.read(line):
            if role is None:
                continue
            z = round(float(segment.end[2]), 4)
            if not explicit_layers and height is not None and height != z:
                _finish_layer(layers, paths, height)
                paths = {}
                height = None
            if height is None:
                height = z
            if role not in paths:
                paths[role] = array("f")
            paths[role].extend((segment.start[0], segment.start[1], segment.end[0], segment.end[1]))
    raise_if_task_cancelled(cancel_check)
    _finish_layer(layers, paths, height)
    if not layers:
        raise ValueError("No deposited toolpaths were found in the sliced file.")
    return ToolpathPreview(tuple(layers), _toolpath_bounds(layers, cancel_check))


def _read_height(value: str, fallback: float | None) -> float | None:
    try:
        height = float(value)
    except ValueError:
        return fallback
    return height if np.isfinite(height) else fallback


def _path_role(feature: str) -> str | None:
    if feature == "custom":
        return None
    if "support" in feature:
        return SUPPORT
    if "wall" in feature or "perimeter" in feature:
        return WALLS
    if "infill" in feature or "surface" in feature or "bridge" in feature:
        return INFILL
    return OTHER


def _finish_layer(layers: list[ToolpathLayer], paths: dict[str, array], height: float | None) -> None:
    if paths and height is not None:
        layers.append(ToolpathLayer(height, {
            role: np.frombuffer(points, dtype=np.float32).reshape(-1, 4) for role, points in paths.items()
        }))


def _toolpath_bounds(layers: list[ToolpathLayer], cancel_check) -> tuple[float, float, float, float]:
    lower = np.full(2, np.inf)
    upper = np.full(2, -np.inf)
    for layer in layers:
        raise_if_task_cancelled(cancel_check)
        for paths in layer.paths.values():
            points = paths.reshape(-1, 2)
            lower = np.minimum(lower, points.min(axis=0))
            upper = np.maximum(upper, points.max(axis=0))
    return float(lower[0]), float(lower[1]), float(upper[0]), float(upper[1])
