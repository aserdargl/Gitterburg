"""Lifecycle contract for Texture Studio history sessions."""

from typing import Protocol

from services.result import Result


class TextureHistoryLifecycle(Protocol):
    """Owns creation and cleanup of one history session."""

    def close(self) -> Result[None]:
        """Remove the current history session."""
        ...

