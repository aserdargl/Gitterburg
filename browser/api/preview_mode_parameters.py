"""Validated browser parameters for shared-engine preview modes."""

from __future__ import annotations

from typing import Any

from services.result import Result

from browser.api.preview_mode_constants import ANISOTROPIC_MODE, GRADIENT_MODE
from browser.api.preview_mode_parameter_constants import (
    ANISOTROPIC_DEFAULTS,
    GRADIENT_BOOLEAN_KEYS,
    GRADIENT_DEFAULTS,
    GRADIENT_TEXT_OPTIONS,
)


def parse_mode_parameters(mode: str, payload: Any) -> Result[dict[str, object]]:
    """Return validated parameters for the requested browser mode."""
    if mode == ANISOTROPIC_MODE:
        return _parse_numeric_parameters(payload, ANISOTROPIC_DEFAULTS, "Anisotropic")
    if mode != GRADIENT_MODE:
        return Result.ok({})
    if payload is not None and not isinstance(payload, dict):
        return Result.fail("Mode parameters must be a JSON object.")
    return _parse_gradient_parameters(payload or {})


def _parse_numeric_parameters(payload: Any, defaults: dict[str, float], label: str) -> Result[dict[str, object]]:
    if payload is not None and not isinstance(payload, dict):
        return Result.fail(f"{label} parameters must be a JSON object.")
    values = payload or {}
    if any(key not in defaults for key in values):
        return Result.fail(f"{label} parameters contain an unsupported field.")
    try:
        return Result.ok({key: float(values.get(key, default)) for key, default in defaults.items()})
    except (TypeError, ValueError):
        return Result.fail(f"{label} parameters contain an invalid value.")


def _parse_gradient_parameters(payload: dict[str, Any]) -> Result[dict[str, object]]:
    if any(key not in GRADIENT_DEFAULTS for key in payload):
        return Result.fail("Gradient parameters contain an unsupported field.")
    try:
        values = {key: _gradient_value(key, payload.get(key, default)) for key, default in GRADIENT_DEFAULTS.items()}
    except (TypeError, ValueError):
        return Result.fail("Gradient parameters contain an invalid value.")
    return Result.ok(values)


def _gradient_value(key: str, value: Any) -> object:
    if key in GRADIENT_BOOLEAN_KEYS:
        if not isinstance(value, bool):
            raise ValueError(key)
        return value
    if key in GRADIENT_TEXT_OPTIONS:
        text = str(value)
        if text not in GRADIENT_TEXT_OPTIONS[key]:
            raise ValueError(text)
        return text
    return float(value)
