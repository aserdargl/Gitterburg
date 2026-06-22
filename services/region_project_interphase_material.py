from __future__ import annotations

from typing import Any

from services.model_entities import GeneratedModel
from services.region_project_domain import TransitionRecipe
from services.region_project_interphase_material_constants import (
    DEFAULT_INTERPHASE_DESCRIPTION,
    DEFAULT_INTERPHASE_MATERIAL_NAME,
    DEFAULT_POISSON_RATIO,
    ELASTIC_MODULUS_PROFILE_KEY,
    INTERPHASE_SHAPE_PROFILE_KEY,
    MATERIAL_DESCRIPTION_WITH_MODULUS_TEMPLATE,
    MATERIAL_DESCRIPTION_WITHOUT_MODULUS_TEMPLATE,
    MATERIAL_NAME_PROFILE_KEY,
    POISSON_RATIO_PROFILE_KEY,
    ZERO_ELASTIC_MODULUS,
)


def apply_interphase_material_metadata(
    model: GeneratedModel,
    transition: TransitionRecipe,
    shape: str,
) -> None:
    """Apply material profile fields and description text to an interphase model."""
    material = interphase_material_name(transition)
    modulus = _elastic_modulus(transition)
    poisson = _poisson_ratio(transition)
    model.profile = _merged_profile(model, shape, material, modulus, poisson)
    model.description = _description(model, shape, material, modulus, poisson)


def interphase_material_name(transition: TransitionRecipe) -> str:
    """Return the normalized material name for an interphase transition."""
    material = getattr(transition, "interphase_material_name", DEFAULT_INTERPHASE_MATERIAL_NAME)
    return str(material or DEFAULT_INTERPHASE_MATERIAL_NAME)


def _elastic_modulus(transition: TransitionRecipe) -> float:
    return float(getattr(transition, "interphase_elastic_modulus", ZERO_ELASTIC_MODULUS) or ZERO_ELASTIC_MODULUS)


def _poisson_ratio(transition: TransitionRecipe) -> float:
    return float(getattr(transition, "interphase_poisson_ratio", DEFAULT_POISSON_RATIO) or DEFAULT_POISSON_RATIO)


def _merged_profile(
    model: GeneratedModel,
    shape: str,
    material: str,
    modulus: float,
    poisson: float,
) -> dict[str, Any]:
    base = dict(getattr(model, "profile", {}) or {})
    return {**base, **_material_profile(shape, material, modulus, poisson)}


def _material_profile(shape: str, material: str, modulus: float, poisson: float) -> dict[str, Any]:
    return {
        INTERPHASE_SHAPE_PROFILE_KEY: shape,
        MATERIAL_NAME_PROFILE_KEY: material,
        ELASTIC_MODULUS_PROFILE_KEY: modulus,
        POISSON_RATIO_PROFILE_KEY: poisson,
    }


def _description(model: GeneratedModel, shape: str, material: str, modulus: float, poisson: float) -> str:
    base = getattr(model, "description", DEFAULT_INTERPHASE_DESCRIPTION)
    return f"{base} | {shape} | {_material_text(material, modulus, poisson)}"


def _material_text(material: str, modulus: float, poisson: float) -> str:
    if modulus > ZERO_ELASTIC_MODULUS:
        return MATERIAL_DESCRIPTION_WITH_MODULUS_TEMPLATE.format(material=material, modulus=modulus, poisson=poisson)
    return MATERIAL_DESCRIPTION_WITHOUT_MODULUS_TEMPLATE.format(material=material, poisson=poisson)

