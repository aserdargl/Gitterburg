from __future__ import annotations

import unittest

from services.model_service_constants import GENERATION_COMPLETED_STAGE
from services.generation_progress import GenerationProgress
from services.model_service_fields import set_generation_stage
from ui_components.main_window_layout import MainWindowLayoutMixin
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


class GenerationCompletedStatusTest(unittest.TestCase):
    """Regression checks for completed generation status preservation."""

    def test_completed_stage_does_not_replace_result_text(self) -> None:
        """A final timer tick must not restore the old completed-only message."""
        host = _StatusHost()
        set_generation_stage(GENERATION_COMPLETED_STAGE)
        MainWindowLayoutMixin._update_generation_progress(host)
        self.assertEqual("Hybrid metrics", host.status.text)

    def test_render_stops_progress_before_writing_final_status(self):
        from unittest.mock import Mock
        from services.render_result import RenderResult

        host = MainWindowGenerationMixin()
        calls = []
        host._try_render_current_model = Mock(return_value=RenderResult.available())
        host._stop_generation_progress_updates = lambda: calls.append("stop")
        host._set_generation_status_text = lambda *args: calls.append(("status", args))
        host._render_current_model("Normal", False)
        self.assertEqual(["stop", ("status", ("Normal", False, True))], calls)

    def test_cancelled_progress_is_hidden_and_reset(self) -> None:
        """A cancelled percentage must not return when the bar is shown again."""
        host = _ProgressHost()

        MainWindowGenerationMixin._reset_generation_progress(host)

        self.assertTrue(host._progress_timer.stopped)
        self.assertEqual(0, host.spinner.value)
        self.assertIn("0%", host.spinner.format)
        self.assertTrue(host.spinner.hidden)


class _Status:
    def __init__(self) -> None:
        self.text = "Hybrid metrics"

    def setText(self, text: str) -> None:
        self.text = text


class _Spinner:
    def __init__(self) -> None:
        self.value = -1
        self.format = ""
        self.hidden = False

    def setValue(self, _value: int) -> None:
        self.value = _value

    def setFormat(self, _value: str) -> None:
        self.format = _value

    def hide(self) -> None:
        self.hidden = True


class _Timer:
    def __init__(self) -> None:
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


class _ProgressHost:
    def __init__(self) -> None:
        self._progress_timer = _Timer()
        self.spinner = _Spinner()


class _StatusHost:
    def __init__(self) -> None:
        self.spinner = _Spinner()
        self.status = _Status()

    def _active_generation_progress(self) -> GenerationProgress:
        return GenerationProgress(GENERATION_COMPLETED_STAGE, 100)


if __name__ == "__main__":
    unittest.main()
