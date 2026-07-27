"""Regression tests for structured UI performance diagnostics."""

from __future__ import annotations

import json
import logging
from io import StringIO
from pathlib import Path
import unittest

from services.ui_performance_constants import (
    UI_EVENT_ACTION_COMPLETED,
    UI_EVENT_ACTION_STARTED,
    UI_EVENT_STEP_COMPLETED,
    UI_PERFORMANCE_LOGGER_NAME,
)
from services.ui_performance_log import (
    begin_ui_performance,
    finish_ui_performance,
    record_ui_performance_step,
)


class UiPerformanceLogTest(unittest.TestCase):
    """Verify UI timing lifecycle and session isolation."""

    def setUp(self) -> None:
        self.stream = StringIO()
        self.logger = logging.getLogger(UI_PERFORMANCE_LOGGER_NAME)
        self.original_handlers = list(self.logger.handlers)
        self.logger.handlers = [logging.StreamHandler(self.stream)]
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False

    def tearDown(self) -> None:
        self.logger.handlers = self.original_handlers

    def test_records_started_steps_and_success(self) -> None:
        """A successful UI action must retain ordered step timings."""
        session = begin_ui_performance("sub_tab_switch", "Gradient")
        record_ui_performance_step("mode_page_created")
        finish_ui_performance(session)
        events = self._events()
        self.assertEqual(UI_EVENT_ACTION_STARTED, events[0]["event"])
        self.assertEqual(UI_EVENT_STEP_COMPLETED, events[1]["event"])
        self.assertEqual(UI_EVENT_ACTION_COMPLETED, events[2]["event"])
        self.assertEqual("success", events[2]["outcome"])

    def test_failure_does_not_leak_into_next_action(self) -> None:
        """A failed action must close before a later action starts."""
        first = begin_ui_performance("sub_tab_switch", "Gradient")
        finish_ui_performance(first, RuntimeError("boom"))
        second = begin_ui_performance("sub_tab_switch", "Normal")
        finish_ui_performance(second)
        events = self._events()
        completed = [event for event in events if event["event"] == UI_EVENT_ACTION_COMPLETED]
        self.assertEqual("failure", completed[0]["outcome"])
        self.assertEqual("success", completed[1]["outcome"])
        self.assertNotEqual(completed[0]["session_id"], completed[1]["session_id"])

    def test_gradient_lazy_page_keeps_detailed_timing_hooks(self) -> None:
        """The old unmeasured Gradient creation path must not return."""
        mode_state = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        mode_pages = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        layout = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertIn("begin_ui_performance(UI_ACTION_SUB_TAB_SWITCH, mode)", mode_state)
        self.assertIn("UI_STEP_MODE_FIELDS_CREATED", mode_pages)
        self.assertIn("UI_STEP_MODE_PAGE_INSTALLED", layout)

    def _events(self) -> list[dict]:
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]


if __name__ == "__main__":
    unittest.main()
