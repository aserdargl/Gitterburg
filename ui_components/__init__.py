"""Lazy public API for desktop UI components."""

from importlib import import_module
from typing import Any

from .public_api_constants import UI_COMPONENT_PUBLIC_EXPORTS


__all__ = list(UI_COMPONENT_PUBLIC_EXPORTS)


def __getattr__(name: str) -> Any:
    """Load a public UI component only when requested."""
    target = UI_COMPONENT_PUBLIC_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attribute_name = target
    value = getattr(import_module(module_name, __name__), attribute_name)
    globals()[name] = value
    return value
