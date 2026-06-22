from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RenderResult:
    """Result of displaying a generated model in the viewport."""

    viewport_available: bool
    error: str | None = None

    @classmethod
    def available(cls) -> "RenderResult":
        """Create a result for a successfully displayed viewport."""
        return cls(viewport_available=True)

    @classmethod
    def unavailable(cls, error: str | None = None) -> "RenderResult":
        """Create a result for a generated model without a usable viewport."""
        return cls(viewport_available=False, error=error)
