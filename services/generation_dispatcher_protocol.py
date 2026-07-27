from __future__ import annotations

from typing import Protocol

from services.generation_dispatcher import GenerationDispatch
from services.generation_request import GenerationRequest


class GenerationDispatcherProtocol(Protocol):
    """Contract for choosing a generation lifecycle action."""

    def dispatch(
        self,
        request: GenerationRequest,
        has_active_thread: bool,
        active_generation_is_preview: bool,
    ) -> GenerationDispatch:
        """Return the action for a prepared generation request."""
        ...

