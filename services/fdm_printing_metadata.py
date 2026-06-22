from __future__ import annotations

from typing import Any

from services.model_service_constants import (
    FDM_ENABLED_KEY,
    FDM_LAYER_PROFILE_KEY,
    FDM_LAYER_THICKNESS_ENABLED_KEY,
    FDM_LAYER_THICKNESS_KEY,
    FDM_NOZZLE_DIAMETER_ENABLED_KEY,
    FDM_NOZZLE_DIAMETER_KEY,
    FDM_NOZZLE_PROFILE_KEY,
)


def add_fdm_profile(profile: dict[str, Any], values: dict[str, Any]) -> None:
    """Add enabled FDM/FFF parameters to a model profile."""
    if not values.get(FDM_ENABLED_KEY):
        return
    _add_profile_value(profile, values, FDM_LAYER_THICKNESS_ENABLED_KEY, FDM_LAYER_THICKNESS_KEY, FDM_LAYER_PROFILE_KEY)
    _add_profile_value(profile, values, FDM_NOZZLE_DIAMETER_ENABLED_KEY, FDM_NOZZLE_DIAMETER_KEY, FDM_NOZZLE_PROFILE_KEY)


def append_fdm_description(description: str, values: dict[str, Any]) -> str:
    """Append enabled FDM/FFF parameters to the model description."""
    if not values.get(FDM_ENABLED_KEY):
        return description
    pieces = _description_pieces(values)
    return f"{description} | FDM/FFF {'; '.join(pieces)}" if pieces else description


def _add_profile_value(profile: dict[str, Any], values: dict[str, Any], enabled_key: str, value_key: str, profile_key: str) -> None:
    if values.get(enabled_key):
        profile[profile_key] = float(values.get(value_key, 0.0) or 0.0)


def _description_pieces(values: dict[str, Any]) -> list[str]:
    pieces = []
    if values.get(FDM_LAYER_THICKNESS_ENABLED_KEY):
        pieces.append(f"layer={float(values.get(FDM_LAYER_THICKNESS_KEY, 0.0)):.3g} mm")
    if values.get(FDM_NOZZLE_DIAMETER_ENABLED_KEY):
        pieces.append(f"nozzle={float(values.get(FDM_NOZZLE_DIAMETER_KEY, 0.0)):.3g} mm")
    return pieces

