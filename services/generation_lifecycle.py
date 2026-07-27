from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from services.generation_request import GenerationRequest
from services.generation_lifecycle_constants import (
    GENERATION_THREAD_GRACEFUL_STOP_MS,
    GENERATION_THREAD_TERMINATE_WAIT_MS,
)


class CancellableGenerationWorker(Protocol):
    """Describes the worker operations needed by the generation lifecycle."""

    def cancel(self) -> None:
        """Request cancellation of the worker."""
        ...


class InterruptibleGenerationThread(Protocol):
    """Describes the thread operations needed by the generation lifecycle."""

    def requestInterruption(self) -> None:
        """Request interruption of the running thread."""
        ...

    def quit(self) -> None:
        """Request the thread event loop to quit."""
        ...

    def terminate(self) -> None:
        """Force the running thread to terminate."""
        ...

    def wait(self, msecs: int) -> bool:
        """Wait for the thread to stop."""
        ...


@dataclass(frozen=True)
class GenerationCancellation:
    """Describes a generation cancellation accepted by the lifecycle."""

    generation_id: int
    mode: str


@dataclass(frozen=True)
class GenerationThreadCompletion:
    """Describes the next action after the active generation thread ends."""

    next_request: GenerationRequest | None
    was_cancelling: bool


class GenerationLifecycle:
    """Tracks active, pending, and cancelled generation requests."""

    def __init__(self) -> None:
        self.active_thread: InterruptibleGenerationThread | None = None
        self.active_worker: CancellableGenerationWorker | None = None
        self.active_request: GenerationRequest | None = None
        self.pending_request: GenerationRequest | None = None
        self.cancelled_generation_ids: set[int] = set()
        self.cancel_in_progress = False

    def start(
        self,
        request: GenerationRequest,
        thread: InterruptibleGenerationThread,
        worker: CancellableGenerationWorker,
    ) -> None:
        """Mark a generation request as active."""
        self.active_request = request
        self.active_thread = thread
        self.active_worker = worker

    def queue(self, request: GenerationRequest) -> None:
        """Store a request to run after the active generation finishes."""
        self.pending_request = request

    def has_active_thread(self) -> bool:
        """Return whether a generation thread is active."""
        return self.active_thread is not None

    def active_generation_is_preview(self) -> bool:
        """Return whether the active request is a preview generation."""
        return bool(self.active_request and self.active_request.preview)

    def has_pending_request(self) -> bool:
        """Return whether a request is waiting for the active thread."""
        return self.pending_request is not None

    def should_ignore_result(self, generation_id: int) -> bool:
        """Return whether a finished or failed signal is stale."""
        if generation_id in self.cancelled_generation_ids:
            return True
        return not self._matches_active_request(generation_id)

    def cancel(self, clear_pending: bool = True) -> GenerationCancellation | None:
        """Cancel the active generation and optionally clear queued work."""
        if self.active_thread is None or self.active_request is None:
            return None
        cancellation = self._build_cancellation()
        self._request_active_stop()
        if clear_pending:
            self.pending_request = None
        return cancellation

    def stop_thread_for_shutdown(self) -> None:
        """Wait for the active generation thread only during app shutdown."""
        if self.active_thread is not None:
            self._stop_active_thread()

    def finish_thread(self) -> GenerationThreadCompletion:
        """Clear active thread state and return the next queued request."""
        active_request = self.active_request
        was_cancelling = self.cancel_in_progress
        self._clear_active_handles()
        if active_request is not None:
            self.cancelled_generation_ids.discard(active_request.generation_id)
        next_request = self._pop_pending_request()
        return GenerationThreadCompletion(next_request, was_cancelling)

    def _matches_active_request(self, generation_id: int) -> bool:
        return bool(self.active_request and self.active_request.generation_id == generation_id)

    def _build_cancellation(self) -> GenerationCancellation:
        request = self.active_request
        if request is None:
            raise RuntimeError("Cannot build a cancellation without an active request.")
        self.cancelled_generation_ids.add(request.generation_id)
        self.cancel_in_progress = True
        return GenerationCancellation(request.generation_id, request.mode)

    def _request_active_stop(self) -> None:
        if self.active_worker is not None:
            self.active_worker.cancel()
        if self.active_thread is not None:
            self.active_thread.requestInterruption()
            self.active_thread.quit()

    def _stop_active_thread(self) -> None:
        thread = self.active_thread
        if thread is None:
            return
        if thread.wait(GENERATION_THREAD_GRACEFUL_STOP_MS):
            return
        thread.terminate()
        thread.wait(GENERATION_THREAD_TERMINATE_WAIT_MS)

    def _clear_active_handles(self) -> None:
        self.active_thread = None
        self.active_worker = None
        self.active_request = None

    def _pop_pending_request(self) -> GenerationRequest | None:
        next_request = self.pending_request
        self.pending_request = None
        self.cancel_in_progress = False
        return next_request
