from __future__ import annotations

import unittest
from pathlib import Path

from services.model_service_constants import GENERATION_COMPLETED_STAGE
from services.generation_progress import GenerationProgress
from services.model_service_fields import set_generation_stage
from ui_components.main_window_layout import MainWindowLayoutMixin


class GenerationCompletedStatusTest(unittest.TestCase):
    """Regression checks for completed generation status preservation."""

    def test_completed_stage_does_not_replace_result_text(self) -> None:
        """A final timer tick must not restore the old completed-only message."""
        host = _StatusHost()
        set_generation_stage(GENERATION_COMPLETED_STAGE)
        MainWindowLayoutMixin._update_generation_progress(host)
        self.assertEqual("Hybrid metrics", host.status.text)

    def test_render_stops_progress_before_writing_final_status(self) -> None:
        """Rendering a completed model must stop progress updates first."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        body = source.split("def _render_current_model", 1)[1].split("def _stop_generation_progress_updates", 1)[0]
        self.assertLess(body.index("_stop_generation_progress_updates"), body.index("_set_generation_status_text"))


class _Status:
    def __init__(self) -> None:
        self.text = "Hybrid metrics"

    def setText(self, text: str) -> None:
        self.text = text


class _Spinner:
    def setValue(self, _value: int) -> None:
        return None

    def setFormat(self, _value: str) -> None:
        return None


class _StatusHost:
    def __init__(self) -> None:
        self.spinner = _Spinner()
        self.status = _Status()

    def _active_generation_progress(self) -> GenerationProgress:
        return GenerationProgress(GENERATION_COMPLETED_STAGE, 100)


if __name__ == "__main__":
    unittest.main()
