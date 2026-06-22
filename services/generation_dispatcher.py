from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from services.generation_request import GenerationRequest


class GenerationDispatchAction(Enum):
    """Supported actions for a prepared generation request."""

    START = "start"
    QUEUE = "queue"
    REPLACE_ACTIVE_PREVIEW = "replace_active_preview"
    SKIP_PREVIEW = "skip_preview"


@dataclass(frozen=True)
class GenerationDispatch:
    """Decision returned for a prepared generation request."""

    action: GenerationDispatchAction
    request: GenerationRequest


class GenerationDispatcher:
    """Decides how a prepared generation request should be handled."""

    def dispatch(
        self,
        request: GenerationRequest,
        has_active_thread: bool,
        active_generation_is_preview: bool,
    ) -> GenerationDispatch:
        """Return the lifecycle action for the request."""
        if not has_active_thread:
            return GenerationDispatch(GenerationDispatchAction.START, request)
        if request.preview and active_generation_is_preview:
            return GenerationDispatch(GenerationDispatchAction.REPLACE_ACTIVE_PREVIEW, request)
        if request.preview:
            return GenerationDispatch(GenerationDispatchAction.SKIP_PREVIEW, request)
        return GenerationDispatch(GenerationDispatchAction.QUEUE, request)

