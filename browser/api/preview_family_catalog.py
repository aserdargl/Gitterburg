from __future__ import annotations

from browser.api.preview_family import PreviewFamily


class PreviewFamilyCatalog:
    """Provides the supported browser preview families."""

    def __init__(self, families: tuple[PreviewFamily, ...]) -> None:
        self._families = families

    def all(self) -> tuple[PreviewFamily, ...]:
        """Return all supported preview families."""
        return self._families

    def default(self) -> PreviewFamily:
        """Return the default family used by the browser workspace."""
        return self._families[0]

    def find(self, family: str) -> PreviewFamily | None:
        """Find a family by its stable API key."""
        return next((item for item in self._families if item.key == family), None)
