from __future__ import annotations

from pathlib import Path
import unittest

from services.generation_lifecycle import GenerationLifecycle
from services.generation_request import GenerationRequest
from services.worker_messages import GENERATION_CANCELLED_MESSAGE


class FakeThread:
    """Test double for interruption-aware generation threads."""

    def __init__(self) -> None:
        self.interrupted = False
        self.quit_requested = False
        self.terminated = False
        self.wait_results = [True]

    def requestInterruption(self) -> None:
        """Record that interruption was requested."""
        self.interrupted = True

    def quit(self) -> None:
        """Record that graceful quit was requested."""
        self.quit_requested = True

    def terminate(self) -> None:
        """Record that forced termination was requested."""
        self.terminated = True

    def wait(self, _msecs: int) -> bool:
        """Return the next configured wait result."""
        return self.wait_results.pop(0) if self.wait_results else True


class FakeWorker:
    """Test double for cancellable generation workers."""

    def __init__(self) -> None:
        self.cancelled = False

    def cancel(self) -> None:
        """Record that cancellation was requested."""
        self.cancelled = True


def make_request(generation_id: int, preview: bool = False) -> GenerationRequest:
    """Build a small generation request for lifecycle tests."""
    return GenerationRequest(
        generation_id=generation_id,
        mode="Normal",
        values={},
        preview=preview,
        mesh_override=None,
        point_budget=None,
        performance_profile="Normal",
        cache_key=str(generation_id),
    )


class GenerationLifecycleTest(unittest.TestCase):
    """Regression tests for generation request lifecycle state."""

    def test_cancel_marks_request_and_interrupts_handles(self) -> None:
        """Cancellation must touch the worker and thread through one service."""
        lifecycle = GenerationLifecycle()
        thread = FakeThread()
        worker = FakeWorker()
        lifecycle.start(make_request(1), thread, worker)

        cancellation = lifecycle.cancel()

        self.assertEqual(1, cancellation.generation_id)
        self.assertTrue(thread.interrupted)
        self.assertTrue(thread.quit_requested)
        self.assertFalse(thread.terminated)
        self.assertTrue(worker.cancelled)
        self.assertTrue(lifecycle.should_ignore_result(1))

    def test_cancel_terminates_thread_when_graceful_stop_fails(self) -> None:
        """Cancellation must force-stop a thread that ignores graceful stop."""
        lifecycle = GenerationLifecycle()
        thread = FakeThread()
        thread.wait_results = [False, True]
        lifecycle.start(make_request(1), thread, FakeWorker())

        lifecycle.cancel()

        self.assertTrue(thread.terminated)

    def test_finish_thread_returns_queued_request(self) -> None:
        """A pending request must be returned after active cleanup."""
        lifecycle = GenerationLifecycle()
        lifecycle.start(make_request(1, preview=True), FakeThread(), FakeWorker())
        lifecycle.queue(make_request(2))

        completion = lifecycle.finish_thread()

        self.assertEqual(2, completion.next_request.generation_id)
        self.assertFalse(lifecycle.has_active_thread())
        self.assertFalse(lifecycle.has_pending_request())

    def test_cancel_message_is_user_stopped(self) -> None:
        """Stop must report the operation as stopped by the user."""
        self.assertEqual("Generation stopped by user.", GENERATION_CANCELLED_MESSAGE)

    def test_main_window_no_longer_owns_generation_state_fields(self) -> None:
        """The old UI-owned lifecycle fields must not return."""
        source = Path("main_ui.py").read_text(encoding="utf-8")

        self.assertNotIn("self._generation_thread = None", source)
        self.assertNotIn("self._pending_generation_request = None", source)
        self.assertIn("self.generation_lifecycle = dependencies.generation_lifecycle", source)


if __name__ == "__main__":
    unittest.main()
