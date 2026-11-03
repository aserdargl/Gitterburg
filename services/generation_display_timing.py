"""Request-local timing from submission through a completed viewport frame."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from time import perf_counter
from uuid import uuid4

from services.generation_phase_profiler import GenerationPhaseProfiler

_ACTIVE = ContextVar("generation_display_timing", default=None)


@dataclass
class GenerationDisplayTiming:
    """Keep worker and UI timings isolated across queued and cached requests."""

    started_at: float = field(default_factory=perf_counter)
    session_id: str = field(default_factory=lambda: uuid4().hex)
    phases: GenerationPhaseProfiler = field(default_factory=GenerationPhaseProfiler)
    viewport_available: bool = False
    error: str = ""
    scene_ready: bool = False
    first_frame_seconds: float | None = None
    render_started_at: float = 0.0
    render_observed: bool = False
    ui_received_at: float = 0.0

    def mark(self, name: str) -> None:
        """Record a milestone relative to the submitted request."""
        self.phases.set(name, perf_counter() - self.started_at)

    def render_started(self, *_args) -> None:
        self.render_started_at = perf_counter()

    def render_finished(self, *_args) -> None:
        now = perf_counter()
        self.phases.add("render_seconds", max(0., now - self.render_started_at))
        self.phases.add("render_count", 1)
        if self.scene_ready and self.first_frame_seconds is None:
            self.first_frame_seconds = now - self.started_at

    def finish(self, request, model, cache_hit: bool, error=None) -> dict:
        """Persist generation and render stages together; durations may nest."""
        from services.generation_performance_log import record_display_performance

        payload = dict(
            session_id=self.session_id, generation_id=request.generation_id,
            mode=request.mode, preview=request.preview, cache_hit=cache_hit,
            outcome="failure" if error is not None else ("success" if self.viewport_available else "unavailable"),
            elapsed_seconds=perf_counter() - self.started_at,
            first_scene_frame_seconds=self.first_frame_seconds,
            viewport_available=self.viewport_available,
            render_observed=self.render_observed,
            error=str(error or self.error), phases=self.phases.snapshot(),
            generation_profile={key: value for key, value in (getattr(model, "profile", {}) or {}).items()
                                if isinstance(value, (bool, int, float, str))},
            timing_boundary="VTK EndEvent; excludes monitor presentation latency",
        )
        record_display_performance(payload)
        return payload


@contextmanager
def use_display_timing(timing):
    token = _ACTIVE.set(timing)
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def current_display_timing():
    return _ACTIVE.get()


def display_step(name):
    """Measure a stage only while a generation request is being displayed."""
    def decorate(function):
        @wraps(function)
        def measured(*args, **kwargs):
            timing = current_display_timing()
            if timing is None:
                return function(*args, **kwargs)
            with timing.phases.measure(name):
                return function(*args, **kwargs)
        return measured
    return decorate


@contextmanager
def observe_display_render(plotter):
    """Measure actual synchronous VTK renders, removing observers on every exit."""
    timing = current_display_timing()
    window = getattr(plotter, "window", None)
    if timing is None or window is None or not hasattr(window, "AddObserver"):
        yield
        return
    timing.render_observed = True
    observers = [window.AddObserver("StartEvent", timing.render_started),
                 window.AddObserver("EndEvent", timing.render_finished)]
    try:
        yield
    finally:
        for observer in observers:
            window.RemoveObserver(observer)
