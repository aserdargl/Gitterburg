from __future__ import annotations

from typing import Protocol


class RuntimeConfiguratorProtocol(Protocol):
    """Configures runtime settings before background work starts."""

    def configure(self, profile: str) -> None:
        """Apply runtime settings for the supplied profile."""
