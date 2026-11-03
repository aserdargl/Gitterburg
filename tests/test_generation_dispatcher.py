from __future__ import annotations

import unittest

from services.generation_dispatcher import (
    GenerationDispatchAction,
    GenerationDispatcher,
)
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
        dispatch = GenerationDispatcher().dispatch(
            make_request(preview=True), True, True
        )

        self.assertIs(GenerationDispatchAction.REPLACE_ACTIVE_PREVIEW, dispatch.action)

    def test_skips_preview_while_full_generation_is_active(self) -> None:
        """A preview request must not interrupt full generation."""
        dispatch = GenerationDispatcher().dispatch(
            make_request(preview=True), True, False
        )

        self.assertIs(GenerationDispatchAction.SKIP_PREVIEW, dispatch.action)

    def test_main_window_run_generator_delegates_dispatch_decision(self):
        from unittest.mock import Mock
        from ui_components.main_window_generation_mixin import MainWindowGenerationMixin

        host = MainWindowGenerationMixin()
        host.generation_lifecycle = Mock()
        host.generation_lifecycle.has_active_thread.return_value = True
        host._active_generation_is_preview = Mock(return_value=False)
        host.generation_dispatcher = Mock()
        for action, method in (
            (GenerationDispatchAction.START, "_start_generation_request"),
            (GenerationDispatchAction.QUEUE, "_queue_generation_request"),
            (
                GenerationDispatchAction.REPLACE_ACTIVE_PREVIEW,
                "_replace_active_preview_request",
            ),
            (GenerationDispatchAction.SKIP_PREVIEW, "_skip_preview_generation"),
        ):
            request = make_request()
            from types import SimpleNamespace

            host.generation_dispatcher.dispatch.return_value = SimpleNamespace(
                action=action, request=request
            )
            callbacks = {
                name: Mock()
                for name in (
                    "_start_generation_request",
                    "_queue_generation_request",
                    "_replace_active_preview_request",
                    "_skip_preview_generation",
                )
            }
            for name, callback in callbacks.items():
                setattr(host, name, callback)
            host._dispatch_generation_request(request)
            host.generation_dispatcher.dispatch.assert_called_with(request, True, False)
            for name, callback in callbacks.items():
                if name == method:
                    callback.assert_called_once_with(request)
                else:
                    callback.assert_not_called()


if __name__ == "__main__":
    unittest.main()
