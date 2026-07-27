from __future__ import annotations

from services.texture.surface_style_catalog import (
    TEXTURE_OPERATION_LABELS,
    TEXTURE_OPERATIONS,
    TEXTURE_RELIEF_OPTIONS,
    TEXTURE_RELIEF_TYPES,
    TEXTURE_ROUGHNESS_OPTIONS,
    TEXTURE_ROUGHNESS_TYPES,
)

_CUSTOM_TEXTURE_TYPE = "custom"


def texture_capabilities() -> dict[str, object]:
    """Return browser-safe Texture operations from the shared catalog."""
    return {
        "operations": [
            _operation(TEXTURE_OPERATIONS[0], TEXTURE_OPERATION_LABELS[0], TEXTURE_RELIEF_OPTIONS, TEXTURE_RELIEF_TYPES),
            _operation(TEXTURE_OPERATIONS[1], TEXTURE_OPERATION_LABELS[1], TEXTURE_ROUGHNESS_OPTIONS, TEXTURE_ROUGHNESS_TYPES),
        ]
    }


def _operation(key: str, label: str, labels: tuple[str, ...], types: tuple[str, ...]) -> dict[str, object]:
    options = [
        {"label": option_label, "type": option_type}
        for option_label, option_type in zip(labels, types)
        if option_type != _CUSTOM_TEXTURE_TYPE
    ]
    return {"key": key, "label": label, "options": options}

