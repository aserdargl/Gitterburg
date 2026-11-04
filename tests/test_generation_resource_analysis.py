"""Generation timelines survive dialog closure and freeze between runs."""

from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from ui_components.chunked_generation_controller import ChunkedGenerationController


def test_timeline_records_without_window_and_freezes_at_finish(qt_application, monkeypatch):
    import ui_components.chunked_generation_controller as module

    clock = [10.0]
    monkeypatch.setattr(module, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(module, "process_memory_bytes", lambda: (20 * 1024**2, 30 * 1024**2))
    window = QWidget()
    window.plotter = None
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    try:
        controller.start(SimpleNamespace(generation_id=1, mode="Normal", preview=True))
        controller.cpu.sample = lambda: 2.0
        clock[0] = 12.0
        controller.update_measurements()
        assert controller.resource_history.samples[0].elapsed == 0.0
        assert controller.resource_history.samples[-1].cpu_cores == 2.0
        controller.show_resource_analysis()
        dialog = controller._resource_dialog
        assert "Recording" in dialog.summary.text()
        dialog.close()
        clock[0] = 13.0
        controller.finish()
        samples = list(controller.resource_history.samples)
        assert samples[-1].elapsed == 3.0
        assert not controller.resource_history.running
        controller.update_measurements()
        assert controller.resource_history.samples == samples
        controller.show_resource_analysis()
        assert controller._resource_dialog is dialog
        assert "Stopped" in dialog.summary.text()
        assert len(dialog.cpu_curve.get_xdata()) == len(samples)
        controller.start(SimpleNamespace(generation_id=2, mode="TPMS", preview=False))
        assert "TPMS" in dialog.summary.text()
        assert controller.resource_history.samples[0].elapsed == 0.0
        assert len(controller.resource_history.samples) < len(samples)
    finally:
        controller.finish()
        window.close()


def test_readout_opens_analysis_by_mouse_and_keyboard(qt_application):
    window = QWidget()
    window.plotter = None
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    try:
        controller.panel.resize(controller.panel.full_width, controller.panel.height())
        controller.panel.show()
        QTest.mouseClick(controller.panel, Qt.MouseButton.LeftButton)
        assert controller._resource_dialog.isVisible()
        assert "No generation" in controller._resource_dialog.summary.text()
        controller._resource_dialog.close()
        QTest.keyClick(controller.panel, Qt.Key.Key_Return)
        assert controller._resource_dialog.isVisible()
    finally:
        controller.panel.close()
        window.close()


def test_csv_exports_original_samples(qt_application, monkeypatch, tmp_path):
    from services.generation_resource_history import GenerationResourceHistory
    from ui_components.generation_resource_dialog import GenerationResourceDialog

    history = GenerationResourceHistory()
    history.start("Normal", 8)
    history.record(0.0, None, 0.0)
    history.record(1.0, 2 * 1024**2, 3.0)
    history.finish()
    dialog = GenerationResourceDialog(history)
    path = tmp_path / "resources.csv"
    monkeypatch.setattr(
        "ui_components.generation_resource_dialog.QFileDialog.getSaveFileName",
        lambda *args: (str(path), "CSV (*.csv)"),
    )
    try:
        dialog._export()
        lines = path.read_text().splitlines()
        assert lines[0] == "elapsed_s,ram_mib,cpu_busy_cores,logical_cpu_count"
        assert lines[1] == "0.0,,0.0,8"
        assert lines[2] == "1.0,2.0,3.0,8"
    finally:
        dialog.close()
