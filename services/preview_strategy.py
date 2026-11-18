"""Central strategy selection for lightweight model previews."""

from __future__ import annotations

from enum import Enum
from math import isclose
from typing import Any

from services.node_sphere_field import node_spheres_enabled
from services.beam_lattice_catalog import SUPPORTED_BEAM_LATTICES, classic_beam_edges
from services.beam_preview_constants import (
    BEAM_PREVIEW_BLOCKED_KEYS,
    BEAM_PREVIEW_BOUNDARY,
    BEAM_PREVIEW_CELL_TOLERANCE,
    BEAM_PREVIEW_FAMILY,
    BEAM_PREVIEW_MAX_SOURCE_SEGMENTS,
    BEAM_PREVIEW_MODE,
)
from services.lattice_variant import normalized_lattice_variant
from services.lattice_variant_constants import LATTICE_VARIANT_STRUT


class PreviewStrategy(Enum):
    """Supported internal representations for Preview generation."""

    MESH = "mesh"
    BEAM_INSTANCES = "beam_instances"


def resolve_preview_strategy(mode: str, values: dict[str, Any]) -> PreviewStrategy:
    """Return the safest preview representation for the supplied request."""
    if values.get("conical_supports") or node_spheres_enabled(values) or not _base_beam_request(mode, values):
        return PreviewStrategy.MESH
    counts = beam_preview_cell_counts(values)
    if counts is None or _estimated_segments(values, counts) > BEAM_PREVIEW_MAX_SOURCE_SEGMENTS:
        return PreviewStrategy.MESH
    return PreviewStrategy.BEAM_INSTANCES


def beam_preview_cell_counts(values: dict[str, Any]) -> tuple[int, int, int] | None:
    """Return complete unit-cell counts, or None for partial-cell dimensions."""
    cell = float(values.get("cell", 0.0) or 0.0)
    dimensions = _dimensions(values)
    if cell <= 0.0 or any(length <= 0.0 for length in dimensions):
        return None
    counts = tuple(max(1, round(length / cell)) for length in dimensions)
    return counts if _counts_are_exact(dimensions, cell, counts) else None


def _base_beam_request(mode: str, values: dict[str, Any]) -> bool:
    structure = str(values.get("tpms", ""))
    return bool(
        mode == BEAM_PREVIEW_MODE
        and str(values.get("lattice_family", "")) == BEAM_PREVIEW_FAMILY
        and structure in SUPPORTED_BEAM_LATTICES
        and str(values.get("boundary", "")) == BEAM_PREVIEW_BOUNDARY
        and normalized_lattice_variant(values.get("lattice_variant")) == LATTICE_VARIANT_STRUT
        and not values.get("imported_geometry")
        and not any(bool(values.get(key)) for key in BEAM_PREVIEW_BLOCKED_KEYS)
    )


def _dimensions(values: dict[str, Any]) -> tuple[float, float, float]:
    return tuple(float(values.get(key, 0.0) or 0.0) for key in ("length", "width", "height"))


def _counts_are_exact(dimensions, cell: float, counts) -> bool:
    return all(
        isclose(length, count * cell, rel_tol=BEAM_PREVIEW_CELL_TOLERANCE, abs_tol=BEAM_PREVIEW_CELL_TOLERANCE)
        for length, count in zip(dimensions, counts)
    )


def _estimated_segments(values: dict[str, Any], counts: tuple[int, int, int]) -> int:
    return len(classic_beam_edges(str(values.get("tpms", "")))) * counts[0] * counts[1] * counts[2]

