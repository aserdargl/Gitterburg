from __future__ import annotations

from services.performance_runtime import configure_runtime


class RuntimeConfiguratorService:
    """Adapts runtime configuration to an injectable service."""

    def configure(self, profile: str) -> None:
        """Apply runtime settings for the supplied performance profile."""
        configure_runtime(profile)
