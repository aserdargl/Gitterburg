from __future__ import annotations

from branding.brand_profile import BrandProfile
from branding.gitterburg_brand import GITTERBURG_BRAND
from branding.kafes_brand import KAFES_BRAND


BRAND_PROFILES = {
    GITTERBURG_BRAND.key: GITTERBURG_BRAND,
    KAFES_BRAND.key: KAFES_BRAND,
}


def brand_profile(key: str) -> BrandProfile:
    """Return the requested brand profile or raise a clear value error."""
    normalized_key = key.strip().lower()
    if normalized_key not in BRAND_PROFILES:
        supported = ", ".join(supported_brand_keys())
        raise ValueError(f"Unsupported brand '{key}'. Expected one of: {supported}")
    return BRAND_PROFILES[normalized_key]


def supported_brand_keys() -> tuple[str, ...]:
    """Return all supported command-line brand identifiers."""
    return tuple(BRAND_PROFILES)

