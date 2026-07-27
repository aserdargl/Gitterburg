from __future__ import annotations

from typing import Any


class RenderMeshTarget:
    """Expose a VTK actor and bounds through the settings mesh contract."""

    def __init__(self, actor: Any, bounds: tuple[float, ...]) -> None:
        self.actor = actor
        self._bounds = bounds

    def bounds(self) -> tuple[float, ...]:
        """Return the current main viewport mesh bounds."""
        return self._bounds

