"""First-paint and sliced project round-trip responsiveness regressions."""
import json
import pytest
from time import perf_counter, sleep

from PySide6.QtCore import QEvent, QObject

from source_behavior_fixtures import behavior_window
from tests.qt_runtime_isolation import drain_qt_runtime, settle_qt_setup
from tests.qt_heartbeat import measure_operation


@pytest.fixture
def window(tmp_path_factory, qt_runtime_isolation):
    """Use a fresh real window and independent settings for each operation."""
    generator = behavior_window.__wrapped__(tmp_path_factory)
    instance = next(generator)
    try:
        yield instance
    finally:
        drain_qt_runtime()
        generator.close()


@pytest.fixture(autouse=True)
def slice_trace(qt_runtime_isolation):
    """Observe the actual production Slot without wrapping or replacing it."""
    from ui_components.gui_slices import GuiSlices

    records = []
    GuiSlices.step_observer = lambda duration, before, after: records.append((duration, before, after))
    yield
    GuiSlices.step_observer = None
    for duration, before, after in sorted(records, reverse=True)[:3]:
        print(f"GUI slice {duration:.1f} ms: {before} -> {after}")


class PaintProbe(QObject):
    def __init__(self, widget):
        super().__init__(widget)
        self.first_paint = None
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Paint and self.first_paint is None:
            self.first_paint = perf_counter()
        return False


def test_tab_first_paint_and_incremental_build(window, monkeypatch):
    from services.mode_page_data import prepare_mode_page_data
    mode = "Gradient"
    placeholder = window.stacked_widget.widget(window.page_index_by_mode[mode])
    probe = PaintProbe(placeholder)
    original_steps = window.page_builder.mode_page_steps

    def prepare(family, mode=None):
        sleep(.3)
        return prepare_mode_page_data(family, mode)

    def steps(*args):
        iterator = original_steps(*args)
        while True:
            try:
                next(iterator)
            except StopIteration as finished:
                return finished.value
            sleep(.01)
            yield

    monkeypatch.setattr("services.mode_page_data.prepare_mode_page_data", prepare)
    monkeypatch.setattr(window.page_builder, "mode_page_steps", steps)
    settle_qt_setup()
    started = []

    def start():
        started.append(perf_counter())
        window.request_sub_tab_switch(mode)
        assert window.stacked_widget.currentWidget() is placeholder

    maximum, p95 = measure_operation(start, lambda: mode in window._created_mode_pages
                                     and not window._navigation_page_building)
    assert maximum < 100
    first_paint = (probe.first_paint - started[0]) * 1000
    assert first_paint < 100
    print(f"tab first paint={first_paint:.1f}; heartbeat max={maximum:.1f}, p95={p95:.1f} ms")


def test_project_sliced_round_trip(window, monkeypatch, tmp_path):
    from services.model_service_constants import CORE_LAYERS_MODE
    errors = []
    monkeypatch.setattr(window, "_report_project_file_error", lambda action, error: errors.append((action, str(error))))
    from ui_components.main_window_project_file_mixin import _prepare_project_objects

    window._ensure_mode_page("Gradient")
    for mode in window.all_modes:
        if mode == "Hybrid" or window._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
            window._ensure_mode_page(mode)
    # Explicitly save Gradient; this must not depend on the previous test.
    window.switch_sub_tab("Gradient")
    library = window.workspace_objects
    expected = window.collect_project_state()
    settle_qt_setup()
    original_serialize = window._serialize_widget_value

    def serialize(widget):
        sleep(.001)
        return original_serialize(widget)

    monkeypatch.setattr(window, "_serialize_widget_value", serialize)
    path = tmp_path / "round-trip.ald.json"
    maximum, p95 = measure_operation(lambda: window._write_project_file(str(path)),
                                     lambda: not window._background_tasks and not window._gui_slice_tasks)
    assert maximum < 100
    assert json.loads(path.read_text(encoding="utf-8")) == expected
    print(f"project snapshot/save: max={maximum:.1f}, p95={p95:.1f} ms")

    monkeypatch.setattr(window, "_serialize_widget_value", original_serialize)
    window.switch_sub_tab("Normal")

    def prepare(state, library):
        sleep(.3)
        return _prepare_project_objects(state, library)

    monkeypatch.setattr("ui_components.main_window_project_file_mixin._prepare_project_objects", prepare)
    maximum, p95 = measure_operation(lambda: window._read_project_file(str(path)),
                                     lambda: not window._background_tasks and not window._gui_slice_tasks,
                                     timeout_ms=15000)
    for _action, error in errors:
        print(error)
    assert not errors, errors
    assert maximum < 100
    assert window.workspace_objects is library
    assert window.collect_project_state() == expected
    print(f"project prepare/restore: max={maximum:.1f}, p95={p95:.1f} ms")
