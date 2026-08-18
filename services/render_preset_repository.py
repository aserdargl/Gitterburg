"""Persistence contract for user-defined Render presets."""

from typing import Protocol

from services.render_preset_state import RenderPresetCollection
from services.result import Result


class RenderPresetRepository(Protocol):
    """Reads and writes the user-defined Render preset collection."""

    def load(self) -> Result[RenderPresetCollection]:
        """Load all Render presets."""
        ...

    def save(self, collection: RenderPresetCollection) -> Result[None]:
        """Persist all Render presets."""
        ...

