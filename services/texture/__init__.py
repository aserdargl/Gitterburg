"""Lazy public API for Texture Studio services."""

from importlib import import_module
from typing import Any

from .public_api_constants import TEXTURE_PUBLIC_EXPORTS


__all__ = list(TEXTURE_PUBLIC_EXPORTS)


def __getattr__(name: str) -> Any:
    """Load a public Texture service only when it is requested."""
    target = TEXTURE_PUBLIC_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attribute_name = target
    value = getattr(import_module(module_name, __name__), attribute_name)
    globals()[name] = value
    return value
