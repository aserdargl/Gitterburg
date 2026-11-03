from __future__ import annotations

import os
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from ui_components.live_input_validation_controller import LiveInputValidationController
import ui_components.main_window_generation_mixin as generation_module
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.status_notification_model import StatusSeverity


def _application() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _shown_validation() -> tuple[QWidget, QLineEdit, LiveInputValidationController]:
    window = QWidget()
    field = QLineEdit(window)
    field.setGeometry(20, 20, 100, 24)
    window.show()
    controller = LiveInputValidationController()
    controller.track("Normal", field)
    controller.show_error("Normal", "Value must be greater than 0.")
    _application().processEvents()
    return window, field, controller


def test_live_validation_appears_beside_input_and_clears() -> None:
    """Corrected Live input must remove its contextual validation message."""
    _application()
    window, field, controller = _shown_validation()
    assert controller._popup is not None
    assert controller._popup.windowFlags() & Qt.WindowType.ToolTip
    assert field.property("liveInputInvalid") is True

    controller.clear("Normal")
    assert controller._popup is None
    assert field.property("liveInputInvalid") is False
    window.close()


def test_live_validation_without_input_stays_non_modal() -> None:
    """A Live error without a tracked field must not create a dialog."""
    _application()
    controller = LiveInputValidationController()

    assert controller.show_error("Normal", "Invalid value") is False
    assert controller._popup is None


def test_preview_failure_does_not_return_to_modal_error_path() -> None:
    """Live preview validation must use contextual feedback, never QMessageBox."""
    contextual: list[tuple[str, str]] = []
    notifications: list[tuple[str, StatusSeverity]] = []
    host = _preview_failure_host(contextual, notifications)
    host._report_generation_failure("Normal", True, "Density must be greater than 0.")
    assert contextual == [("Normal", "Density must be greater than 0.")]
    assert notifications == [("Normal: Density must be greater than 0.", StatusSeverity.ERROR)]


def test_successful_live_preview_clears_validation() -> None:
    """A valid Live preview result must close the prior input warning."""
    cleared: list[str] = []
    host = _successful_preview_host(cleared)

    host._handle_generation_finished(1, "Normal", True, "cache", object())

    assert cleared == ["Normal"]


def test_corrected_value_clears_warning_before_worker_starts(monkeypatch) -> None:
    """Synchronous Live validation must close the warning without worker delay."""
    cleared: list[str] = []
    host = MainWindowGenerationMixin()
    host.live_input_validation_controller = _ClearSpy(cleared)
    monkeypatch.setattr(generation_module, "validate_model_values", lambda *_args: None)

    host._validate_live_preview_values("Normal", True, {})

    assert cleared == ["Normal"]


def _preview_failure_host(contextual: list, notifications: list) -> MainWindowGenerationMixin:
    host = MainWindowGenerationMixin()
    host.mode_titles = {"Normal": "Normal"}
    host.tr = lambda _key: "{mode}: {error}"
    host._split_error_message = lambda error: (str(error), None)
    host.publish_status_notification = lambda text, severity: notifications.append((text, severity))
    host.live_input_validation_controller = _ValidationSpy(contextual)
    host._report_error = lambda *_args: (_ for _ in ()).throw(AssertionError("modal path used"))
    return host


def _successful_preview_host(cleared: list[str]) -> MainWindowGenerationMixin:
    host = MainWindowGenerationMixin()
    host.generation_lifecycle = _LifecycleStub()
    host.live_input_validation_controller = _ClearSpy(cleared)
    host._store_generated_model = lambda *_args: None
    host._mark_current_model_kind = lambda *_args: None
    host._update_wall_layers_thickness_result = lambda *_args: None
    host._render_current_model = lambda *_args: None
    host._show_rust_acceleration_warning = lambda: None
    return host


class _ValidationSpy:
    def __init__(self, calls: list[tuple[str, str]]) -> None:
        self._calls = calls

    def show_error(self, mode: str, message: str) -> bool:
        """Record contextual validation calls."""
        self._calls.append((mode, message))
        return True


class _ClearSpy:
    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    def clear(self, mode: str) -> None:
        """Record validation clear calls."""
        self._calls.append(mode)


class _LifecycleStub:
    @property
    def active_request(self):
        from services.generation_display_timing import GenerationDisplayTiming
        return SimpleNamespace(direct_geometry=False, generation_id=1, display_timing=GenerationDisplayTiming())

    def should_ignore_result(self, _generation_id: int) -> bool:
        """Accept the simulated worker result."""
        return False

    def has_pending_request(self) -> bool:
        """Report no newer preview request."""
        return False
