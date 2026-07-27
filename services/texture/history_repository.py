"""Storage contract for Texture Studio geometry history."""

from typing import Any, Protocol

from services.result import Result

from .history_state import TextureGeometryState, TextureHistoryReference


class TextureHistoryRepository(Protocol):
    """Persists and restores Texture Studio geometry states."""

    def save(self, mesh: Any, selected_faces: set[int]) -> Result[TextureHistoryReference]:
        """Persist one geometry state."""
        ...

    def load(self, reference: TextureHistoryReference) -> Result[TextureGeometryState]:
        """Restore one geometry state."""
        ...

    def delete(self, reference: TextureHistoryReference) -> Result[None]:
        """Delete one persisted geometry state."""
        ...

