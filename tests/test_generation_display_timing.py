"""Worker, cached, and stale generation requests keep separate timing records."""

from types import SimpleNamespace

import pytest

from services.generation_display_timing import (
    GenerationDisplayTiming, current_display_timing, display_step,
    observe_display_render, use_display_timing,
)
from services.generation_request import GenerationRequest
from ui_components.generation_display_profiling import profile_generation_display


def request(index=1):
    return GenerationRequest(index, "Normal", {}, False, None, None, "normal", "key")


class Window:
    def __init__(self):
        self.observers = {}
        self.counter = 0

    def AddObserver(self, event, callback):
        self.counter += 1
        self.observers[self.counter] = (event, callback)
        return self.counter

    def RemoveObserver(self, token):
        del self.observers[token]

    def emit(self, event):
        for name, callback in list(self.observers.values()):
            if name == event:
                callback()


def test_only_completed_scene_frame_is_timed_and_observers_are_removed():
    timing = GenerationDisplayTiming()
    window = Window()
    with use_display_timing(timing):
        with pytest.raises(RuntimeError, match="render failed"):
            with observe_display_render(SimpleNamespace(window=window)):
                window.emit("StartEvent")
                window.emit("EndEvent")
                assert timing.first_frame_seconds is None
                timing.scene_ready = True
                window.emit("StartEvent")
                window.emit("EndEvent")
                assert timing.first_frame_seconds is not None
                raise RuntimeError("render failed")
    assert window.observers == {}
    assert timing.phases.snapshot()["render_count"] == 2
    assert current_display_timing() is None


def test_cached_result_uses_its_own_session_and_cache_miss_does_not_finish(monkeypatch):
    events = []
    monkeypatch.setattr("services.generation_performance_log.record_display_performance", events.append)

    class Owner:
        hit = False
        current_model = SimpleNamespace(profile={"field": .1})

        @profile_generation_display(cached=True)
        def render(self, _request):
            if self.hit:
                current_display_timing().viewport_available = True
            return self.hit

    owner = Owner()
    first, second = request(), request(2)
    assert first.display_timing is not second.display_timing
    assert not owner.render(first)
    assert not events
    owner.hit = True
    assert owner.render(second)
    assert events[0]["session_id"] == second.display_timing.session_id
    assert events[0]["cache_hit"] and events[0]["outcome"] == "success"
    assert "worker_generation_seconds" not in events[0]["phases"]


def test_stale_result_does_not_finish_the_active_request(monkeypatch):
    events = []
    monkeypatch.setattr("services.generation_performance_log.record_display_performance", events.append)

    class Owner:
        generation_lifecycle = SimpleNamespace(active_request=request(2), should_ignore_result=lambda _: True)

        @profile_generation_display()
        def handle(self, generation_id):
            assert current_display_timing() is None

    Owner().handle(1)
    Owner().handle(2)
    assert not events


def test_failed_step_is_timed_and_parent_context_is_restored():
    first, second = GenerationDisplayTiming(), GenerationDisplayTiming()

    @display_step("mesh_seconds")
    def failure():
        raise ValueError("failed")

    with use_display_timing(first):
        with pytest.raises(ValueError), use_display_timing(second):
            failure()
        assert current_display_timing() is first
    assert "mesh_seconds" in second.phases.snapshot()
    assert not first.phases.snapshot()


def test_unavailable_viewport_is_not_reported_as_success(monkeypatch):
    events = []
    monkeypatch.setattr("services.generation_performance_log.record_display_performance", events.append)
    item = request()
    item.display_timing.error = "No viewport"
    item.display_timing.finish(item, None, False)
    assert events[0]["outcome"] == "unavailable"
    assert events[0]["first_scene_frame_seconds"] is None
