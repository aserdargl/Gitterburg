from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

from services.result import Result
from browser.api.constants import (
    CELL_SIZE_RANGE_ERROR,
    DENSITY_RANGE_ERROR,
    DIMENSIONS_VALUE_ERROR,
    MAX_CELL_SIZE_MM,
    MAX_DENSITY_PERCENT,
    MESH_SIZE_RANGE_ERROR,
    MIN_CELL_SIZE_MM,
    MIN_DENSITY_PERCENT,
)
from constants import MESH_SPACING_MAX_MM, MESH_SPACING_MIN_MM
from services.mesh_representation import (
    DEFAULT_MESH_REPRESENTATION,
    MESH_REPRESENTATIONS,
)
from services.tetra_interior_policy import DEFAULT_ADAPTIVE_TETRA_INTERIOR
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_mode_parameters import parse_mode_parameters


@dataclass(frozen=True)
class PreviewRequest:
    """Validated parameters for a lightweight shared-engine web preview."""

    family: str
    structure: str
    morphology: str
    mode: str
    length: float
    width: float
    height: float
    cell_size: float
    density: float
    mesh_size: float
    mesh_representation: str
    adaptive_tetra_interior: bool
    mode_parameters: dict[str, object]


def parse_preview_request(payload: Any, family_catalog: PreviewFamilyCatalog) -> Result[PreviewRequest]:
    """Parse an untrusted JSON payload into a validated preview request."""
    if not isinstance(payload, dict):
        return Result.fail("Preview request must be a JSON object.")
    values = _coerce_values(payload)
    if not values.is_success:
        return Result.fail(values.error or "Invalid numeric preview values.")
    return _validated_request(payload, values.value, family_catalog)


def _coerce_values(payload: dict[str, Any]) -> Result[tuple[float, ...]]:
    try:
        values = _numeric_values(payload)
    except (TypeError, ValueError):
        return Result.fail("Preview dimensions, density, and mesh size must be numeric.")
    return Result.ok(values)


def _numeric_values(payload: dict[str, Any]) -> tuple[float, ...]:
    return (
        float(payload.get("length")),
        float(payload.get("width")),
        float(payload.get("height")),
        float(payload.get("cellSize")),
        float(payload.get("density")),
        float(payload.get("meshSize")),
    )


def _validated_request(
    payload: dict[str, Any],
    values: tuple[float, ...] | None,
    family_catalog: PreviewFamilyCatalog,
) -> Result[PreviewRequest]:
    if values is None:
        return Result.fail("Preview numeric values are required.")
    family, structure, morphology, mode = _request_context(payload, family_catalog)
    error = _validation_error(family, structure, morphology, mode, values, family_catalog)
    if error:
        return Result.fail(error)
    return _request_with_parameters(
        payload, family, structure, morphology, mode, values,
    )


def _request_context(payload, family_catalog) -> tuple[str, str, str, str]:
    family = str(payload.get("family", ""))
    structure = str(payload.get("structure", ""))
    morphology = str(payload.get("morphology", ""))
    definition = family_catalog.find(family)
    mode = str(payload.get("mode", definition.mode if definition else ""))
    return family, structure, morphology, mode


def _request_with_parameters(
    payload, family, structure, morphology, mode, values,
) -> Result[PreviewRequest]:
    parameters = parse_mode_parameters(mode, payload.get("modeParameters"))
    if not parameters.is_success:
        return Result.fail(parameters.error or "Invalid mode parameters.")
    return _build_request(
        payload, family, structure, morphology, mode, values, parameters.value or {},
    )


def _build_request(
    payload, family, structure, morphology, mode, values, parameters,
) -> Result[PreviewRequest]:
    representation = str(payload.get("meshRepresentation", DEFAULT_MESH_REPRESENTATION))
    if representation not in MESH_REPRESENTATIONS:
        return Result.fail("The requested mesh representation is not supported.")
    adaptive = payload.get("adaptiveTetraInterior", DEFAULT_ADAPTIVE_TETRA_INTERIOR)
    if not isinstance(adaptive, bool):
        return Result.fail("Adaptive tetra interior must be a boolean.")
    request = PreviewRequest(
        family, structure, morphology, mode, *values, representation, adaptive, parameters,
    )
    return Result.ok(request)


def _validation_error(
    family: str,
    structure: str,
    morphology: str,
    mode: str,
    values: tuple[float, ...],
    family_catalog: PreviewFamilyCatalog,
) -> str | None:
    definition = family_catalog.find(family)
    if definition is None or not definition.supports(structure, morphology) or not definition.supports_mode(mode):
        return "The requested preview family, structure, or morphology is not supported."
    return _range_validation_error(values)


def _range_validation_error(values: tuple[float, ...]) -> str | None:
    length, width, height, cell_size, density, mesh_size = values
    if not all(isfinite(value) and value > 0.0 for value in (length, width, height)):
        return DIMENSIONS_VALUE_ERROR
    if not MIN_CELL_SIZE_MM <= cell_size <= MAX_CELL_SIZE_MM:
        return CELL_SIZE_RANGE_ERROR
    if not MIN_DENSITY_PERCENT <= density <= MAX_DENSITY_PERCENT:
        return DENSITY_RANGE_ERROR
    if not MESH_SPACING_MIN_MM <= mesh_size <= MESH_SPACING_MAX_MM:
        return MESH_SIZE_RANGE_ERROR
    return None
