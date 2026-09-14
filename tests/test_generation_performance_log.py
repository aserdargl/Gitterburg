from __future__ import annotations

import json
import logging
from io import StringIO
import unittest

from services.generation_performance_constants import (
    GENERATION_EVENT_COMPLETED,
    GENERATION_EVENT_PHASE_COMPLETED,
    GENERATION_EVENT_STARTED,
    GENERATION_PERFORMANCE_LOGGER_NAME,
)
from services.generation_performance_log import (
    begin_generation_performance,
    finish_generation_performance,
    record_generation_stage,
)
from services.model_generation_result import generate_model_result
from services.result import Result


class _Model:
    vertices = [1, 2, 3]
    faces = [1]
    profile = {"grid": 0.25, "backend": "rust", "nested": {"ignored": True}}


class GenerationPerformanceLogTest(unittest.TestCase):
    """Regression tests for structured generation performance logging."""

    def setUp(self) -> None:
        self.stream = StringIO()
        self.logger = logging.getLogger(GENERATION_PERFORMANCE_LOGGER_NAME)
        self.original_handlers = list(self.logger.handlers)
        self.logger.handlers = [logging.StreamHandler(self.stream)]
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False

    def tearDown(self) -> None:
        self.logger.handlers = self.original_handlers

    def test_records_start_phases_and_success_summary(self) -> None:
        """A successful generation must record phases and mesh metrics."""
        session = begin_generation_performance("Normal", True, 24, 50_000)
        record_generation_stage("grid creation")
        record_generation_stage("mesh extraction")
        finish_generation_performance(session, Result.ok(_Model()))
        events = self._events()
        self.assertEqual(events[0]["event"], GENERATION_EVENT_STARTED)
        self.assertEqual(events[1]["event"], GENERATION_EVENT_PHASE_COMPLETED)
        self.assertEqual(events[-1]["event"], GENERATION_EVENT_COMPLETED)
        self.assertEqual(events[-1]["vertices"], 3)
        self.assertNotIn("nested", events[-1]["profile"])
        self.assertIsInstance(events[-1]["rust_acceleration_enabled"], bool)

    def test_records_failure_without_leaking_old_session(self) -> None:
        """A failure must be logged and the next run must get a new session."""
        first = begin_generation_performance("Normal", False, None, None)
        finish_generation_performance(first, Result.fail("boom"))
        second = begin_generation_performance("Gradient", False, None, None)
        finish_generation_performance(second, Result.ok(_Model()))
        events = self._events()
        completed = [item for item in events if item["event"] == GENERATION_EVENT_COMPLETED]
        self.assertEqual(completed[0]["outcome"], "failure")
        self.assertNotEqual(completed[0]["session_id"], completed[1]["session_id"])

    def test_result_boundary_still_emits_performance_events(self) -> None:
        """The shared generation path must not bypass performance logging."""
        result = generate_model_result("Normal", {}, None, None, None, False)
        events = self._events()
        self.assertFalse(result.is_success)
        self.assertEqual(events[0]["event"], GENERATION_EVENT_STARTED)
        self.assertEqual(events[-1]["event"], GENERATION_EVENT_COMPLETED)
        self.assertEqual(events[-1]["outcome"], "failure")

    def test_request_settings_survive_generation_failure(self) -> None:
        """A failed model must retain the settings needed for reproduction."""
        values = {"tpms": "BCC", "mesh": 0.4, "z_origin": "centered"}
        result = generate_model_result("Normal", values, None, None, None, False)
        self.assertFalse(result.is_success)
        self.assertEqual(self._events()[0]["values"], values)

    def test_iteration_updates_are_grouped_into_one_phase(self) -> None:
        """Frequent solver updates must not create synchronous log noise."""
        session = begin_generation_performance("Spinodal", False, None, None)
        record_generation_stage("Cahn-Hilliard iteration 1/200")
        record_generation_stage("Cahn-Hilliard iteration 2/200")
        finish_generation_performance(session, Result.ok(_Model()))
        phases = [
            item for item in self._events()
            if item["event"] == GENERATION_EVENT_PHASE_COMPLETED
        ]
        self.assertEqual(len(phases), 1)
        self.assertEqual(phases[0]["phase"], "Cahn-Hilliard iterations")

    def _events(self) -> list[dict]:
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]


if __name__ == "__main__":
    unittest.main()
