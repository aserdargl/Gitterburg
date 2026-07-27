from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.result import Result
from browser.api.constants import FUSION_AXES, MAX_DENSITY_PERCENT, MIN_DENSITY_PERCENT
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_request import PreviewRequest, parse_preview_request


@dataclass(frozen=True)
class FusionPreviewRequest:
    """Validated two-structure Fusion preview request."""

    primary: PreviewRequest
    secondary_family: str
    secondary_structure: str
    secondary_morphology: str
    secondary_density: float
    axis: str
    merge_method: str


def parse_fusion_preview_request(
    payload: Any,
    family_catalog: PreviewFamilyCatalog,
    merge_methods: tuple[str, ...],
) -> Result[FusionPreviewRequest]:
    """Parse an untrusted browser Fusion request."""
    primary = parse_preview_request(payload, family_catalog)
    if not primary.is_success or primary.value is None:
        return Result.fail(primary.error or "Invalid primary Fusion structure.")
    return _validated_fusion(payload, primary.value, family_catalog, merge_methods)


def _validated_fusion(
    payload: dict[str, Any],
    primary: PreviewRequest,
    family_catalog: PreviewFamilyCatalog,
    merge_methods: tuple[str, ...],
) -> Result[FusionPreviewRequest]:
    values = _fusion_values(payload)
    if not values.is_success or values.value is None:
        return Result.fail(values.error or "Invalid Fusion values.")
    family, structure, morphology, density, axis, method = values.value
    error = _fusion_error(family, structure, morphology, density, axis, method, family_catalog, merge_methods)
    if error:
        return Result.fail(error)
    return Result.ok(FusionPreviewRequest(primary, family, structure, morphology, density, axis, method))


def _fusion_values(payload: dict[str, Any]) -> Result[tuple[str, str, str, float, str, str]]:
    try:
        density = float(payload.get("secondaryDensity"))
    except (TypeError, ValueError):
        return Result.fail("Secondary density must be numeric.")
    return Result.ok((
        str(payload.get("secondaryFamily", "")),
        str(payload.get("secondaryStructure", "")),
        _secondary_morphology(payload),
        density,
        str(payload.get("axis", "")),
        str(payload.get("mergeMethod", "")),
    ))


def _secondary_morphology(payload: dict[str, Any]) -> str:
    family = str(payload.get("secondaryFamily", ""))
    if family == "tpms":
        return str(payload.get("secondaryMorphology", payload.get("morphology", "Solid")))
    if family == "lattice":
        return str(payload.get("secondaryMorphology", "Strut"))
    return ""


def _fusion_error(
    family: str,
    structure: str,
    morphology: str,
    density: float,
    axis: str,
    method: str,
    family_catalog: PreviewFamilyCatalog,
    merge_methods: tuple[str, ...],
) -> str | None:
    definition = family_catalog.find(family)
    if definition is None or not definition.supports(structure, morphology):
        return "The secondary Fusion structure is not supported."
    if not MIN_DENSITY_PERCENT <= density <= MAX_DENSITY_PERCENT:
        return "Secondary density is outside the supported preview range."
    if axis not in FUSION_AXES or method not in merge_methods:
        return "The requested Fusion axis or merge method is not supported."
    return None
