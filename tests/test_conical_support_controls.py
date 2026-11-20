"""Exercise the actual shared workbench and support settings lifecycle."""

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tests.test_bottom_workbench_layout import window  # noqa: F401
from tests.test_conical_supports import box
from services.conical_supports import SUPPORTS_KEY, add_conical_supports, remove_conical_support, support_source


@pytest.mark.parametrize("supports_enabled", [False, True])
def test_output_menu_exports_surface_with_current_support_state(window, monkeypatch, tmp_path, supports_enabled):
    from ui_components.sticky_actions_bar import STICKY_STL_EXPORT_BUTTON_TEXT

    controls = window.conical_supports
    source = box()
    monkeypatch.setattr(window, "current_mode", "Normal")
    monkeypatch.setattr(window, "current_model", source)
    monkeypatch.setattr(window, "current_model_is_visual_preview", False)
    monkeypatch.setattr(window, "generation_format", "3MF")
    controls.section.setChecked(supports_enabled)
    controls.timer.stop()
    if supports_enabled:
        model = add_conical_supports(source, controls.options())
        window.current_model = remove_conical_support(model, 0)

    generation_requests = []

    def ensure_product(action):
        generation_requests.append(action)
        action()

    def select_path(owner, default_name, *, mesh_format):
        return mesh_format, str(tmp_path / f"model.{mesh_format.lower()}")

    monkeypatch.setattr(window, "ensure_product_for_action", ensure_product)
    monkeypatch.setattr("ui_components.main_window_geometry_project_mixin.select_mesh_export_path", select_path)
    monkeypatch.setattr(window, "_start_background_task", lambda _id, _status, task, *_args: task())
    try:
        menu = window.sticky_output_btn.menu()
        menu.aboutToShow.emit()
        for label in (STICKY_STL_EXPORT_BUTTON_TEXT, "Save 3MF..."):
            next(action for action in menu.actions() if action.text() == label).trigger()

        assert (tmp_path / "model.stl").stat().st_size > 84
        assert (tmp_path / "model.3mf").stat().st_size > 0
        assert len(generation_requests) == (0 if supports_enabled else 2)
    finally:
        controls.section.setChecked(False)
        controls.timer.stop()


@pytest.mark.parametrize("supports_enabled", [False, True])
def test_step_export_checks_support_state(window, monkeypatch, supports_enabled):
    controls = window.conical_supports
    tasks = []
    monkeypatch.setattr(window, "_current_export_sources", lambda: (None, None))
    monkeypatch.setattr(window, "_start_background_task", lambda *args, **kwargs: tasks.append(args))
    controls.section.setChecked(supports_enabled)
    try:
        window._start_step_solid_export("model.step")

        assert len(tasks) == (0 if supports_enabled else 1)
        if supports_enabled:
            assert window.status.text() == "Export conical supports as STL or 3MF."
    finally:
        controls.section.setChecked(False)
        controls.timer.stop()


def test_toggle_settings_reversible_application_and_deferred_export(window, monkeypatch):
    controls = window.conical_supports
    source = box()
    window.current_model = source
    window.current_model_is_visual_preview = False
    pending = []

    def dispatch(task_id, status, task, success, failure):
        pending.append((task, success))
        return True

    monkeypatch.setattr(window, "_start_background_task", dispatch)
    assert controls.options() is None
    assert controls.section.isVisible()
    assert all(field.isHidden() for field in controls.fields.values())
    QTest.mouseClick(controls.section, Qt.MouseButton.LeftButton, pos=QPoint(18, 10))
    assert controls.section.isChecked()
    assert all(field.isVisible() and field.isEnabled() for field in controls.fields.values())
    controls.timer.stop()
    controls.sync_model()
    assert controls.busy
    exports = []
    assert controls.defer_export(lambda: exports.append(window.current_model))
    task, success = pending.pop()
    success(task())
    assert len(exports) == 1
    assert SUPPORTS_KEY in exports[0].profile
    assert support_source(window.current_model) is source
    old_count = window.current_model.profile["support_count"]
    controls.fields["spacing"].setValue(1.)
    controls.timer.stop()
    controls.sync_model()
    task, success = pending.pop()
    success(task())
    assert window.current_model.profile["support_count"] > old_count
    assert controls.fields["spacing"].value() == 1.
    assert "Support spacing: 2.2 mm" in controls.message.toolTip()
    assert not controls.defer_export(lambda: None)
    controls.fields["count"].setValue(7)
    assert not controls.fields["spacing"].isEnabled()
    controls.timer.stop()
    assert controls.defer_export(lambda: exports.append(window.current_model))
    task, success = pending.pop()
    success(task())
    assert exports[-1].profile["support_count"] == 7
    assert controls.message.text() == "7 supports applied."
    QTest.mouseClick(controls.section, Qt.MouseButton.LeftButton, pos=QPoint(18, 10))
    controls.timer.stop()
    controls.sync_model()
    assert window.current_model is source
    assert controls.section.isVisible()
    assert all(field.isHidden() for field in controls.fields.values())
    controls.fields["spacing"].setValue(5.)
    controls.fields["count"].setValue(0)
    controls.timer.stop()


def test_stale_support_job_never_replaces_new_product(window, monkeypatch):
    controls = window.conical_supports
    window.current_model = box()
    pending = []
    monkeypatch.setattr(window, "_start_background_task",
                        lambda _id, _status, task, done, _failed: pending.append((task, done)) or True)
    controls.section.setChecked(True)
    controls.timer.stop()
    controls.sync_model()
    task, done = pending.pop()
    newer = box()
    window.current_model = newer
    done(task())
    assert window.current_model is newer
    controls.timer.stop()
    controls.section.setChecked(False)
    controls.timer.stop()


def test_enabling_on_beam_preview_requests_a_surface_model(window, monkeypatch):
    from dataclasses import replace

    controls = window.conical_supports
    window.current_model = replace(box(), beam_preview_geometry=object())
    requested = []
    monkeypatch.setattr(window, "run_generator", lambda mode, preview=False: requested.append((mode, preview)))
    controls.section.setChecked(True)
    controls.timer.stop()
    controls.sync_model()
    assert requested == [(window.current_mode, window.current_model_is_visual_preview)]
    controls.section.setChecked(False)
    controls.timer.stop()


def test_delete_only_intercepts_armed_ctrl_click_and_defers_export(window, monkeypatch):
    controls = window.conical_supports
    controls.section.setChecked(True)
    model = add_conical_supports(box(), controls.options())
    monkeypatch.setattr(window, "current_model", model)
    monkeypatch.setattr(window, "current_model_is_visual_preview", True)
    controls.schedule()
    assert not controls.delete_button.isEnabled()
    window.current_model_is_visual_preview = False
    controls.schedule()
    controls.timer.stop()
    assert controls.delete_button.isEnabled()
    viewport = QWidget()
    viewport._vtk_position = lambda event: (int(event.position().x()), int(event.position().y()))
    viewport.installEventFilter(controls)
    monkeypatch.setattr(window, "preview_vtk_widget", viewport)
    clicks = []
    monkeypatch.setattr(controls, "_delete_at", lambda *args: clicks.append(args))
    click = QPoint(20, 20)
    ctrl = Qt.KeyboardModifier.ControlModifier
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(viewport, left, ctrl, click)
    controls.delete_button.click()
    QTest.mouseClick(viewport, left, pos=click)
    QTest.mousePress(viewport, left, ctrl, click)
    QTest.mouseMove(viewport, QPoint(90, 90))
    QTest.mouseRelease(viewport, left, ctrl, click)
    assert not clicks
    QTest.mouseClick(viewport, left, ctrl, click)
    assert clicks == [(model, (20, 20))]

    pending = []
    exports = []
    camera = []
    monkeypatch.setattr(window, "_start_background_task",
                        lambda _, status, task, done, failed: pending.append((task, done)) or True)
    monkeypatch.setattr(window, "_render_current_model", lambda *args, **kwargs: camera.append(kwargs))
    controls._build_model(model, controls.options(), lambda: remove_conical_support(model, 0), deleting=True)
    assert controls.exports_edited_model()
    assert controls.defer_export(lambda: exports.append(window.current_model.profile["support_count"]))
    task, done = pending.pop()
    done(task())
    assert exports == [3]
    assert controls.delete_button.isChecked()
    assert controls.delete_button.isEnabled()
    assert camera == [{"preserve_camera": True}]
    controls.section.setChecked(False)
    assert not controls.delete_button.isChecked()
    controls.timer.stop()


def test_support_section_fits_minimum_and_default_sizes(window):
    directory = Path("artifacts/ui_screenshots/conical_supports")
    directory.mkdir(parents=True, exist_ok=True)
    controls = window.conical_supports
    window.showNormal()
    advanced_panel = window._grouped_inspectors[window.current_mode].panels[-1].parentWidget()
    for width, height in ((1360, 880), (1120, 700)):
        window.resize(width, height)
        QApplication.processEvents()
        page = window.stacked_widget.currentWidget()
        section = controls.section
        assert advanced_panel.isAncestorOf(section)
        assert page.isAncestorOf(section)
        page.ensureWidgetVisible(section)
        assert section.isVisible()
        assert page.widget().width() <= page.viewport().width()
        window.grab().save(str(directory / f"workbench_{width}.png"))
    controls.section.setChecked(True)
    controls.fields["count"].setValue(7)
    QApplication.processEvents()
    page.ensureWidgetVisible(controls.section)
    window.grab().save(str(directory / "workbench_active_1120.png"))
    controls.section.grab().save(str(directory / "settings_active.png"))
    controls.section.setChecked(False)
    controls.fields["count"].setValue(0)
    controls.timer.stop()


def test_support_settings_persist_and_section_is_shared_across_tabs(window, monkeypatch):
    monkeypatch.setattr("ui_components.topology_viewport.TopologyViewport.enter", lambda self: None)
    controls = window.conical_supports
    controls.section.setChecked(True)
    controls.fields["height"].setValue(3.0)
    controls.fields["count"].setValue(9)
    saved = window._collect_left_panel_state()
    controls.section.setChecked(False)
    controls.fields["height"].setValue(4.0)
    controls.fields["count"].setValue(0)
    key = f"{SUPPORTS_KEY}_height"
    enabled_key = f"{SUPPORTS_KEY}_enabled"
    window._apply_left_panel_input_values(saved["inputs"], saved["version"],
                                          {key, enabled_key, f"{SUPPORTS_KEY}_count"})
    assert controls.section.isChecked()
    assert controls.fields["height"].value() == 3.0
    assert controls.fields["count"].value() == 9
    monkeypatch.setattr(window, "_load_left_panel_state", lambda: saved)
    window._restore_left_panel_state()
    assert controls.options() is None
    assert controls.fields["height"].value() == 3.0

    for tab, _label in window.main_tabs:
        window.switch_main_tab(tab)
        QApplication.processEvents()
        mode = window.current_mode
        advanced = window.page_meta[mode].get("advanced_group")
        if advanced is not None:
            assert advanced.isAncestorOf(controls.section), tab
            advanced.setChecked(True)
        else:
            inspector = window._grouped_inspectors[mode]
            advanced_panel = inspector.panels[-1].parentWidget()
            assert advanced_panel.isAncestorOf(controls.section), tab
        assert controls.section.isVisible(), tab
        assert controls.options() is None
        if advanced is not None:
            controls.section.setChecked(True)
            advanced.setChecked(False)
            assert not controls.section.isVisible()
            assert controls.options()["count"] == 9
            controls.section.setChecked(False)
    controls.fields["height"].setValue(5.0)
    controls.fields["count"].setValue(0)
    controls.timer.stop()
