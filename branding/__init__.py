"""Public brand-selection API for the shared application codebase."""

from branding.active_brand import (
    active_brand,
    configure_brand_from_arguments,
    select_brand,
)
from branding.brand_catalog import brand_profile, supported_brand_keys
from branding.brand_profile import BrandProfile

__all__ = [
    "BrandProfile",
    "active_brand",
    "brand_profile",
    "configure_brand_from_arguments",
    "select_brand",
    "supported_brand_keys",
]

