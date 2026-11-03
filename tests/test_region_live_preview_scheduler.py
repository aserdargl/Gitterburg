from __future__ import annotations

import unittest

from ui_components.region_live_preview_constants import (
    REGION_LIVE_PREVIEW_INTERVAL_MS,
    REGION_LIVE_PREVIEW_MODE,
    REGION_LOCAL_LIVE_KEY,
)
from ui_components.region_live_preview_scheduler import RegionLivePreviewScheduler


class FakeSignal:
    """Small signal test double that records callbacks."""

    def __init__(self) -> None:
        self.callbacks = []

    def connect(self, callback) -> None:
        """Record a connected callback."""
        self.callbacks.append(callback)


class FakeTimer:
    """Small timer test double for scheduler tests."""

    def __init__(self, parent: object) -> None:
        self.parent = parent
        self.timeout = FakeSignal()
        self.interval = 0
        self.single_shot = False
        self.start_count = 0
        self.stop_count = 0

    def setSingleShot(self, value: bool) -> None:
        """Record single-shot state."""
        self.single_shot = value

    def setInterval(self, value: int) -> None:
        """Record timer interval."""
        self.interval = value

    def start(self) -> None:
        """Record timer start calls."""
        self.start_count += 1

    def stop(self) -> None:
        """Record timer cancellation calls."""
        self.stop_count += 1


class TimerFactory:
    """Creates and records fake timers."""

    def __init__(self) -> None:
        self.timers: list[FakeTimer] = []

    def __call__(self, parent: object) -> FakeTimer:
        """Create a fake timer for a parent."""
        timer = FakeTimer(parent)
        self.timers.append(timer)
        return timer


class LiveButton:
    """Small live-toggle test double."""

    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        """Return whether local live preview is enabled."""
        return self._checked


class RegionLivePreviewSchedulerTest(unittest.TestCase):
    """Regression tests for region-local live preview scheduling."""

    def test_disabled_local_live_does_not_create_timer(self) -> None:
        """Disabled local live preview must not schedule work."""
        factory = TimerFactory()
        scheduler = RegionLivePreviewScheduler(factory)
        scheduler.schedule(object(), {REGION_LOCAL_LIVE_KEY: LiveButton(False)}, REGION_LIVE_PREVIEW_MODE, lambda: None)
        self.assertEqual([], factory.timers)

    def test_other_mode_does_not_create_timer(self) -> None:
        """Region local preview must only run in Region Studio mode."""
        factory = TimerFactory()
        scheduler = RegionLivePreviewScheduler(factory)
        scheduler.schedule(object(), {REGION_LOCAL_LIVE_KEY: LiveButton(True)}, "Contacts", lambda: None)
        self.assertEqual([], factory.timers)

    def test_enabled_region_preview_reuses_timer(self) -> None:
        """Enabled region preview must reuse one configured timer per control."""
        factory = TimerFactory()
        scheduler = RegionLivePreviewScheduler(factory)
        control = {REGION_LOCAL_LIVE_KEY: LiveButton(True)}
        scheduler.schedule("parent", control, REGION_LIVE_PREVIEW_MODE, lambda: None)
        scheduler.schedule("parent", control, REGION_LIVE_PREVIEW_MODE, lambda: None)
        self.assertEqual(1, len(factory.timers))
        self.assertEqual(2, factory.timers[0].start_count)
        self.assertEqual(REGION_LIVE_PREVIEW_INTERVAL_MS, factory.timers[0].interval)

    def test_region_mixin_delegates_scheduling(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin

        host = RegionStudioGenerationMixin()
        host.app = SimpleNamespace(region_live_preview_scheduler=Mock(), current_mode="Region Studio")
        host._region_studio_generate_single_region = Mock()
        control = {}
        host._region_studio_schedule_single_region(control)
        call = host.app.region_live_preview_scheduler.schedule.call_args
        self.assertEqual((host.app, control, "Region Studio"), call.args[:3])
        call.args[3]()
        host._region_studio_generate_single_region.assert_called_once_with(control, preview=True)

    def test_cancel_all_stops_queued_previews(self) -> None:
        """Stop and Clear must cancel every queued local preview."""
        factory = TimerFactory()
        scheduler = RegionLivePreviewScheduler(factory)
        control = {REGION_LOCAL_LIVE_KEY: LiveButton(True)}
        scheduler.schedule("parent", control, REGION_LIVE_PREVIEW_MODE, lambda: None)

        self.assertTrue(scheduler.cancel_all())
        self.assertEqual(1, factory.timers[0].stop_count)
        self.assertFalse(scheduler.cancel_all())


if __name__ == "__main__":
    unittest.main()
