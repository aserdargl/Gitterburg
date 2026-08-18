"""Build direct beam-instance Preview models without volume meshing."""

from __future__ import annotations

from math import pi
from time import perf_counter
from typing import Any, Callable

import numpy as np

from core.analysis import MeshStats, find_density_threshold
from core.libraries import lattice_library
from services.beam_lattice_catalog import classic_beam_edges
from services.beam_preview_constants import (
    BEAM_DIRECT_BACKEND,
    BEAM_DIRECT_DESCRIPTION_SUFFIX,
    BEAM_PREVIEW_BACKEND,
    BEAM_PREVIEW_BEAM_COUNT_KEY,
    BEAM_PREVIEW_COORDINATE_DECIMALS,
    BEAM_PREVIEW_DESCRIPTION_SUFFIX,
    BEAM_PREVIEW_FULL_ROTATION,
    BEAM_PREVIEW_NODE_COUNT_KEY,
    BEAM_PREVIEW_PROFILE_KEY,
    BEAM_PREVIEW_SAMPLE_POINTS,
)
from services.beam_preview_geometry import BeamPreviewGeometry
from services.lattice_variant_constants import LATTICE_VARIANT_STRUT
from services.generation_request_constants import GENERATION_DIRECT_GEOMETRY_VALUE_KEY
from services.model_entities import GeneratedModel
from services.model_service_constants import FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from services.preview_strategy import beam_preview_cell_counts

CancelCheck = Callable[[], bool] | None
EMPTY_VERTICES = np.empty((0, 3), dtype=np.float32)
EMPTY_FACES = np.empty((0, 3), dtype=np.int32)


def build_beam_preview_model(values: dict[str, Any], cancel_check: CancelCheck) -> GeneratedModel:
    """Build a GeneratedModel carrying only instanced beam transforms."""
    started = perf_counter()
    _raise_if_cancelled(cancel_check)
    geometry = _build_geometry(values)
    _raise_if_cancelled(cancel_check)
    elapsed = perf_counter() - started
    return GeneratedModel(**_model_values(values, geometry, elapsed))


def _build_geometry(values: dict[str, Any]) -> BeamPreviewGeometry:
    cell = float(values["cell"])
    counts = beam_preview_cell_counts(values)
    if counts is None:
        raise ValueError("Beam preview requires complete unit cells.")
    segments = _repeated_segments(str(values["tpms"]), cell, counts)
    centers, directions, lengths = _segment_transforms(segments)
    nodes = np.unique(segments.reshape(-1, 3), axis=0).astype(np.float32)
    return BeamPreviewGeometry(centers, directions, lengths, nodes, _beam_radius(values), _bounds(values))


def _repeated_segments(name: str, cell: float, counts: tuple[int, int, int]) -> np.ndarray:
    edges = np.asarray(classic_beam_edges(name), dtype=np.float32)
    origins = _cell_origins(counts, cell)
    segments = origins[:, None, None, :] + edges[None, :, :, :] * cell
    flat = segments.reshape(-1, 6)
    rounded = np.round(flat, BEAM_PREVIEW_COORDINATE_DECIMALS)
    return np.unique(rounded, axis=0).reshape(-1, 2, 3).astype(np.float32)


def _cell_origins(counts: tuple[int, int, int], cell: float) -> np.ndarray:
    axes = tuple(np.arange(count, dtype=np.float32) * cell for count in counts)
    grids = np.meshgrid(*axes, indexing="ij")
    return np.column_stack(tuple(grid.ravel() for grid in grids)).astype(np.float32)


def _segment_transforms(segments: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    delta = segments[:, 1] - segments[:, 0]
    lengths = np.linalg.norm(delta, axis=1).astype(np.float32)
    valid = lengths > 0.0
    centers = ((segments[valid, 0] + segments[valid, 1]) * 0.5).astype(np.float32)
    directions = (delta[valid] / lengths[valid, None]).astype(np.float32)
    return centers, directions, lengths[valid]


def _beam_radius(values: dict[str, Any]) -> float:
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "")) == THICKNESS_CONTROL_MODE:
        return max(float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0) * 0.5, 0.0)
    threshold = _density_threshold(str(values["tpms"]), float(values["density"]))
    return threshold * float(values["cell"]) / (BEAM_PREVIEW_FULL_ROTATION * pi)


def _density_threshold(name: str, density: float) -> float:
    axis = np.linspace(0.0, BEAM_PREVIEW_FULL_ROTATION * pi, BEAM_PREVIEW_SAMPLE_POINTS, endpoint=False, dtype=np.float32)
    grids = np.meshgrid(axis, axis, axis, indexing="ij")
    field = lattice_library(name, *grids)
    return find_density_threshold(field, np.ones(field.shape, dtype=bool), density)


def _bounds(values: dict[str, Any]) -> tuple[float, float, float, float, float, float]:
    length, width, height = (float(values[key]) for key in ("length", "width", "height"))
    return 0.0, length, 0.0, width, 0.0, height


def _model_values(values: dict[str, Any], geometry: BeamPreviewGeometry, elapsed: float) -> dict[str, Any]:
    density = float(values["density"]) / 100.0
    dimensions = tuple(float(values[key]) for key in ("length", "width", "height"))
    direct = bool(values.get(GENERATION_DIRECT_GEOMETRY_VALUE_KEY))
    backend = BEAM_DIRECT_BACKEND if direct else BEAM_PREVIEW_BACKEND
    suffix = BEAM_DIRECT_DESCRIPTION_SUFFIX if direct else BEAM_PREVIEW_DESCRIPTION_SUFFIX
    geometry_value = {"beam_lattice_geometry" if direct else "beam_preview_geometry": geometry}
    return {
        "vertices": EMPTY_VERTICES, "faces": EMPTY_FACES,
        "stats": MeshStats(density, 1.0 - density, density * float(np.prod(dimensions)), 0.0),
        "thickness_field": geometry.radius, "visualization_field": None,
        "visualization_label": backend, "title": f'{values["tpms"]} | {backend}',
        "description": f'rho={values["density"]:g}% | {LATTICE_VARIANT_STRUT} | {suffix}',
        "profile": _profile(geometry, elapsed, backend), "grid_min": (0.0, 0.0, 0.0),
        "grid_max": dimensions, "grid_shape": beam_preview_cell_counts(values),
        **geometry_value,
    }


def _profile(geometry: BeamPreviewGeometry, elapsed: float, backend: str) -> dict[str, float | str]:
    return {
        "total": elapsed,
        "field_backend": backend,
        BEAM_PREVIEW_PROFILE_KEY: BEAM_PREVIEW_BACKEND,
        BEAM_PREVIEW_BEAM_COUNT_KEY: float(len(geometry.centers)),
        BEAM_PREVIEW_NODE_COUNT_KEY: float(len(geometry.nodes)),
        "geometry_backend": backend,
    }


def _raise_if_cancelled(cancel_check: CancelCheck) -> None:
    if cancel_check is not None and cancel_check():
        from services.model_service import GenerationCancelledError

        raise GenerationCancelledError("Generation cancelled.")
