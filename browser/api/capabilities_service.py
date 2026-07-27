from __future__ import annotations

from collections.abc import Callable
from typing import Any

from browser.api.constants import API_REVISION
from browser.api.preview_family_catalog import PreviewFamilyCatalog


class CapabilitiesService:
    """Describes features currently available through the browser adapter."""

    def __init__(
        self,
        family_catalog: PreviewFamilyCatalog,
        fusion_method_provider: Callable[[], tuple[str, ...]],
        texture_provider: Callable[[], dict[str, object]],
        navigation_provider: Callable[[], dict[str, object]],
    ) -> None:
        self._family_catalog = family_catalog
        self._fusion_method_provider = fusion_method_provider
        self._texture_provider = texture_provider
        self._navigation_provider = navigation_provider

    def get(self) -> dict[str, Any]:
        """Return versioned engine and migration capabilities."""
        return {
            "apiVersion": "v1",
            "apiRevision": API_REVISION,
            "engine": "python-rust-local",
            "preview": self._preview_capabilities(),
            "fusion": self._fusion_capabilities(),
            "texture": self._texture_provider(),
            "navigation": self._navigation_provider(),
            "migration": self._migration_capabilities(),
        }

    def _preview_capabilities(self) -> dict[str, Any]:
        default = self._family_catalog.default()
        return {
            **default.to_dict(),
            "families": [family.to_dict() for family in self._family_catalog.all()],
        }

    def _fusion_capabilities(self) -> dict[str, object]:
        return {
            "axes": ["X", "Y", "Z"],
            "mergeMethods": list(self._fusion_method_provider()),
        }

    @staticmethod
    def _migration_capabilities() -> list[dict[str, str]]:
        return [
            {"name": "TPMS, Truss Lattice, and Porous Preview", "status": "available"},
            {"name": "Gradient and Anisotropic Modes", "status": "available"},
            {"name": "Browser Project Files", "status": "available"},
            {"name": "CAD and Region Studio", "status": "desktop"},
            {"name": "Browser Texture Preview", "status": "available"},
            {"name": "Engineering Export", "status": "available"},
        ]
