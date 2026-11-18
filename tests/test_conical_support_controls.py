"""Exercise the actual shared workbench and support settings lifecycle."""

from pathlib import Path

from PySide6.QtWidgets import QApplication

from tests.test_bottom_workbench_layout import window  # noqa: F401
from tests.test_conical_supports import box
from services.conical_supports import SUPPORTS_KEY, support_source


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
    controls.button.click()
    assert controls.dialog.isVisible()
    assert all(field.isEnabled() for field in controls.fields.values())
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
    controls.fields["spacing"].setValue(3.)
    controls.timer.stop()
    controls.sync_model()
    task, success = pending.pop()
    success(task())
    assert window.current_model.profile["support_count"] > old_count
    controls.button.click()
    controls.timer.stop()
    controls.sync_model()
    assert window.current_model is source
    assert not controls.dialog.isVisible()
    assert all(not field.isEnabled() for field in controls.fields.values())


def test_stale_support_job_never_replaces_new_product(window, monkeypatch):
    controls = window.conical_supports
    window.current_model = box()
    pending = []
    monkeypatch.setattr(window, "_start_background_task",
                        lambda _id, _status, task, done, _failed: pending.append((task, done)) or True)
    controls.button.setChecked(True)
    controls.timer.stop()
    controls.sync_model()
    task, done = pending.pop()
    newer = box()
    window.current_model = newer
    done(task())
    assert window.current_model is newer
    controls.timer.stop()
    controls.button.setChecked(False)
    controls.timer.stop()


def test_enabling_on_beam_preview_requests_a_surface_model(window, monkeypatch):
    from dataclasses import replace

    controls = window.conical_supports
    window.current_model = replace(box(), beam_preview_geometry=object())
    requested = []
    monkeypatch.setattr(window, "run_generator", lambda mode, preview=False: requested.append((mode, preview)))
    controls.button.setChecked(True)
    controls.timer.stop()
    controls.sync_model()
    assert requested == [(window.current_mode, window.current_model_is_visual_preview)]
    controls.button.setChecked(False)
    controls.timer.stop()


def test_support_button_fits_minimum_and_default_sizes(window):
    directory = Path("artifacts/ui_screenshots/conical_supports")
    directory.mkdir(parents=True, exist_ok=True)
    controls = window.conical_supports
    window.showNormal()
    for width, height in ((1360, 880), (1120, 700)):
        window.resize(width, height)
        for _ in range(6):
            QApplication.processEvents()
        bar = window.feature_workbench.command_bar
        button = controls.button
        assert button.isVisible()
        rect = button.rect()
        assert bar.rect().contains(button.mapTo(bar, rect.topLeft()))
        assert bar.rect().contains(button.mapTo(bar, rect.bottomRight()))
        window.grab().save(str(directory / f"workbench_{width}.png"))
    controls.button.setChecked(True)
    controls.show_settings()
    QApplication.processEvents()
    controls.dialog.grab().save(str(directory / "settings_active.png"))
    controls.button.setChecked(False)
    controls.timer.stop()


def test_support_settings_geometry_is_restored(window):
    from PySide6.QtWidgets import QDialog
    from services.window_size_state import bind_window_size_state

    dialog = window.conical_supports.dialog
    dialog.showNormal()
    dialog.resize(430, 360)
    dialog.move(80, 90)
    QApplication.processEvents()
    normal = dialog.geometry()
    dialog.showMaximized()
    QApplication.processEvents()
    dialog.hide()
    restored = QDialog(window)
    bind_window_size_state(restored, "conical_support_settings")
    restored.show()
    QApplication.processEvents()
    assert restored.isMaximized()
    restored.showNormal()
    QApplication.processEvents()
    assert restored.size() == normal.size()
    assert restored.geometry().topLeft() == normal.topLeft()
    restored.close()
    dialog.showNormal()
    dialog.hide()
