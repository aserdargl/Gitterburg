from __future__ import annotations

from pathlib import Path
import unittest

from services.generation_dispatcher import GenerationDispatchAction, GenerationDispatcher
from services.generation_request import GenerationRequest


def make_request(preview: bool = False) -> GenerationRequest:
    """Build a small generation request for dispatch tests."""
    return GenerationRequest(
        generation_id=1,
        mode="Normal",
        values={},
        preview=preview,
        mesh_override=None,
        point_budget=None,
        performance_profile="Normal",
        cache_key="cache",
    )


class GenerationDispatcherTest(unittest.TestCase):
    """Regression tests for generation dispatch decisions."""

    def test_starts_when_no_generation_is_active(self) -> None:
        """Idle lifecycle must start the request immediately."""
        dispatch = GenerationDispatcher().dispatch(make_request(), False, False)

        self.assertIs(GenerationDispatchAction.START, dispatch.action)

    def test_queues_full_generation_while_active(self) -> None:
        """A full generation request must queue behind active work."""
        dispatch = GenerationDispatcher().dispatch(make_request(), True, False)

        self.assertIs(GenerationDispatchAction.QUEUE, dispatch.action)

    def test_replaces_active_preview_with_new_preview(self) -> None:
        """A preview request must replace another active preview."""
        dispatch = GenerationDispatcher().dispatch(make_request(preview=True), True, True)

        self.assertIs(GenerationDispatchAction.REPLACE_ACTIVE_PREVIEW, dispatch.action)

    def test_skips_preview_while_full_generation_is_active(self) -> None:
        """A preview request must not interrupt full generation."""
        dispatch = GenerationDispatcher().dispatch(make_request(preview=True), True, False)

        self.assertIs(GenerationDispatchAction.SKIP_PREVIEW, dispatch.action)

    def test_main_window_run_generator_delegates_dispatch_decision(self) -> None:
        """The main UI must not own the dispatch decision tree."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("def _dispatch_generation_request", source)
        self.assertIn("self.generation_dispatcher.dispatch", source)
        self.assertNotIn("if self.generation_lifecycle.has_active_thread():", source)


if __name__ == "__main__":
    unittest.main()

