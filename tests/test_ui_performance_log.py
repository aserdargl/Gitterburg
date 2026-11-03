"""Regression tests for structured UI performance diagnostics."""

from __future__ import annotations

from source_behavior_fixtures import behavior_window as behavior_window

import json
import logging
from io import StringIO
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
        self.original_level = self.logger.level
        self.original_propagate = self.logger.propagate
        self.logger.handlers = [logging.StreamHandler(self.stream)]
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False

    def tearDown(self) -> None:
        self.logger.handlers = self.original_handlers
        self.logger.setLevel(self.original_level)
        self.logger.propagate = self.original_propagate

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


    def _events(self) -> list[dict]:
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]


if __name__ == "__main__":
    unittest.main()


def test_gradient_lazy_page_keeps_detailed_timing_hooks(window, caplog, monkeypatch):
    from services.ui_performance_constants import UI_ACTION_SUB_TAB_SWITCH, UI_STEP_MODE_FIELDS_CREATED, UI_STEP_MODE_PAGE_INSTALLED
    caplog.set_level(logging.INFO, logger=UI_PERFORMANCE_LOGGER_NAME)
    monkeypatch.setattr(logging.getLogger(UI_PERFORMANCE_LOGGER_NAME), "propagate", True)
    window.switch_sub_tab("Gradient")
    events = [json.loads(record.message) for record in caplog.records if record.name == UI_PERFORMANCE_LOGGER_NAME]
    assert any(event.get("action") == UI_ACTION_SUB_TAB_SWITCH for event in events)
    steps = {event.get("step") for event in events}
    assert {UI_STEP_MODE_FIELDS_CREATED, UI_STEP_MODE_PAGE_INSTALLED} <= steps
