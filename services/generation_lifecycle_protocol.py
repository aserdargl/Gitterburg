from __future__ import annotations

from typing import Protocol

from services.generation_lifecycle import (
    CancellableGenerationWorker,
    GenerationCancellation,
    GenerationThreadCompletion,
    InterruptibleGenerationThread,
)
from services.generation_request import GenerationRequest


class GenerationLifecycleProtocol(Protocol):
    """Contract for active, pending, and cancelled generation work."""

    active_request: GenerationRequest | None

    def start(
        self,
        request: GenerationRequest,
        thread: InterruptibleGenerationThread,
        worker: CancellableGenerationWorker,
    ) -> None:
        """Mark a request as active."""
        ...

    def queue(self, request: GenerationRequest) -> None:
        """Queue a request behind active work."""
        ...

    def has_active_thread(self) -> bool:
        """Return whether generation is active."""
        ...

    def active_generation_is_preview(self) -> bool:
        """Return whether active work is a preview."""
        ...

    def has_pending_request(self) -> bool:
        """Return whether a request is queued."""
        ...

    def should_ignore_result(self, generation_id: int) -> bool:
        """Return whether a worker result is stale."""
        ...

    def cancel(
        self,
        clear_pending: bool = True,
    ) -> GenerationCancellation | None:
        """Cancel active generation."""
        ...

    def stop_thread_for_shutdown(self) -> None:
        """Stop active work during shutdown."""
        ...

    def finish_thread(self) -> GenerationThreadCompletion:
        """Finish active work and expose queued work."""
        ...

