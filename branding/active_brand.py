from __future__ import annotations

from collections.abc import Sequence

from branding.brand_catalog import brand_profile
from branding.brand_profile import BrandProfile


BRAND_ARGUMENT = "--brand"
DEFAULT_BRAND_KEY = "gitterburg"
_active_brand = brand_profile(DEFAULT_BRAND_KEY)


def active_brand() -> BrandProfile:
    """Return the process-wide brand selected by the composition root."""
    return _active_brand


def select_brand(key: str) -> BrandProfile:
    """Select and return the active process-wide brand profile."""
    global _active_brand
    _active_brand = brand_profile(key)
    return _active_brand


def configure_brand_from_arguments(arguments: Sequence[str]) -> list[str]:
    """Select a brand from CLI arguments and return Qt-safe arguments."""
    cleaned_arguments = list(arguments)
    if BRAND_ARGUMENT not in cleaned_arguments:
        return cleaned_arguments
    argument_index = cleaned_arguments.index(BRAND_ARGUMENT)
    if argument_index + 1 >= len(cleaned_arguments):
        raise ValueError(f"{BRAND_ARGUMENT} requires a brand name")
    select_brand(cleaned_arguments[argument_index + 1])
    del cleaned_arguments[argument_index : argument_index + 2]
    return cleaned_arguments

