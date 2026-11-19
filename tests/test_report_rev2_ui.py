"""Real command routing, cancellation, and saved preferences after the revision."""

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QScrollArea

from test_bottom_workbench_layout import window as window, settle, dispose_window


@pytest.fixture(autouse=True)
def no_native_topology(monkeypatch):
    from ui_components.topology_viewport import TopologyViewport
    monkeypatch.setattr(TopologyViewport, "enter", lambda self: None)
    monkeypatch.setattr(TopologyViewport, "leave", lambda self: None)


@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
@pytest.mark.parametrize("language", ["EN", "TR"])
def test_command_geometry_in_both_languages(window, size, language):
    window.resize(*size)
    window.current_language = language
    window.apply_language()
    for family, mode in (("lattice", "Normal"), ("texture", "Texture Studio"),
                         ("printing", "FDM"), ("topology", "Topology Optimization")):
        window.switch_main_tab(family)
        window.switch_sub_tab(mode)
        settle()
        assert window.size().width() == size[0]
        tabs = window.main_tab_bar
        assert tabs.rect().contains(tabs.tabRect(tabs.count() - 1))
        bar = window.feature_workbench.command_bar
        buttons = [b for b in bar.findChildren(QPushButton) if b.isVisible() and b.property("workbenchCommand")]
        rects = [(b, QRect(b.mapTo(bar, QPoint()), b.size())) for b in buttons]
        for button, rect in rects:
            assert bar.rect().contains(rect), (mode, button.text(), rect, bar.rect())
        for i, (button, rect) in enumerate(rects):
            for other, other_rect in rects[i + 1:]:
                assert not rect.intersects(other_rect), (mode, button.text(), other.text())
        readout = window.chunked_generation.panel
        assert readout.width() >= readout.tiny_width, (mode, readout.width(), readout.tiny_width)
        assert readout.displayed_text()
        scroll = window.findChild(QScrollArea, "rightToolbarScroll")
        assert scroll.verticalScrollBar().maximum() == 0
        assert window.section_button.isVisible()
        assert not window.status_stop_button.isVisible()


def test_cancel_retains_slot_and_waits_for_worker(window, monkeypatch):
    window.current_language = "EN"
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    settle()
    button = window.sticky_generate_btn
    before = button.geometry()
    active = [True]
    cancelled = []
    monkeypatch.setattr(window.generation_lifecycle, "has_active_thread", lambda: active[0])
    monkeypatch.setattr(window, "stop_active_operations", lambda: cancelled.append(True))
    window.workspace_commands.sync()
    assert button.text() == "Stop" and button.isEnabled()
    button.click()
    assert cancelled == [True]
    assert button.text() == "Stopping..." and not button.isEnabled()
    settle()
    assert button.geometry() == before
    assert button.text() == "Stopping..."
    active[0] = False
    window.workspace_commands.sync()
    assert button.text() == "Generate" and button.isEnabled()


def test_escape_in_editor_keeps_local_cancel(window, monkeypatch):
    from ui_components.custom_widgets import _EditableLabel
    active = [True]
    monkeypatch.setattr(window.generation_lifecycle, "has_active_thread", lambda: active[0])
    cancelled = []
    monkeypatch.setattr(window, "stop_active_operations", lambda: cancelled.append(True))
    editor = _EditableLabel("Saved", window)
    editor.show()
    QTest.mouseDClick(editor, Qt.MouseButton.LeftButton)
    editor.setText("Unsaved")
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert editor.text() == "Saved"
    assert not cancelled
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert cancelled == [True]
    active[0] = False
    window.workspace_commands.sync()
    editor.deleteLater()


def test_saved_chunked_and_inspector_survive_reopening(window):
    from main_ui import GitterburgApp
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState
    window.switch_main_tab("lattice")
    window.resize(1360, 880)
    window._set_input_panel_width(410, update_controls=True, remember_manual=True)
    window.chunked_generation.button.setChecked(True)
    window._save_left_panel_state()
    reopened = GitterburgApp(build_default_main_window_dependencies(
        generate_region_model, generate_region_project, replace_region_in_project_model), MainWindowInitialState())
    try:
        reopened.show()
        settle()
        assert reopened.chunked_generation.button.isChecked()
        assert reopened.inspector_width == 410
        for family in ("tpms", "printing", "texture", "lattice"):
            reopened.switch_main_tab(family)
            settle()
            assert reopened.chunked_generation.button.isChecked()
            assert reopened.inspector_width == 410
    finally:
        dispose_window(reopened)
        window.chunked_generation.button.setChecked(False)


def test_topology_and_fdm_dispatch_through_shared_slot(window, monkeypatch):
    calls = []
    window.switch_main_tab("topology")
    monkeypatch.setattr(window.topology_workspace, "optimize", lambda: calls.append("optimize"))
    monkeypatch.setattr(window.topology_workspace, "export_result", lambda: calls.append("export"))
    window.sticky_generate_btn.setEnabled(True)
    assert window.topology_actions_group.size().isEmpty()
    window.sticky_generate_btn.click()
    window.sticky_output_btn.menu().actions()[0].trigger()
    window.switch_main_tab("printing")
    monkeypatch.setattr(window, "apply_fdm_printing_settings", lambda: calls.append("fdm"))
    window.sticky_generate_btn.click()
    assert calls == ["optimize", "export", "fdm"]
    assert window.printing_generate_button is window.sticky_generate_btn
    assert window.topology_page.optimize_button is window.sticky_generate_btn
    assert window.sticky_preview_btn.isHidden()


@pytest.mark.parametrize("family,mode", [("lattice", "Hybrid"), ("tpms", "Custom Field")])
def test_live_toggle_follows_header_stretch(window, family, mode):
    window.switch_main_tab(family)
    window.switch_sub_tab(mode)
    header = window.page_builder._mode_header_layouts[mode]
    live = window.inputs[window.live_preview_policy.toggle_key(mode)]
    stretch = next(i for i in range(header.count()) if header.itemAt(i).spacerItem() is not None)
    assert header.indexOf(live) > stretch


def test_multiple_tools_share_sample_selector_row(window):
    window.switch_main_tab("multiple")
    settle()
    combo = window.multiple_sample_combo
    assert combo.parentWidget() is window.multiple_chain_button.parentWidget()
    assert combo.mapTo(window, QPoint()).y() == window.multiple_chain_button.mapTo(window, QPoint()).y()


def test_opacity_filter_only_observes_application_while_open(window):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QWidget
    from ui_components.fusion_pages import _HybridOpacityCloser
    outside = QWidget(window)
    panel = QWidget(window)
    button = QPushButton(window)
    class Filter(_HybridOpacityCloser):
        observed = 0
        def eventFilter(self, watched, event):
            if watched is outside and event.type() == QEvent.Type.User:
                self.observed += 1
            return super().eventFilter(watched, event)
    observer = Filter(button, panel)
    QApplication.sendEvent(outside, QEvent(QEvent.Type.User))
    assert observer.observed == 0
    panel.show()
    QApplication.sendEvent(outside, QEvent(QEvent.Type.User))
    assert observer.observed == 1
    panel.hide()
    QApplication.sendEvent(outside, QEvent(QEvent.Type.User))
    assert observer.observed == 1
    for widget in (outside, panel, button):
        widget.deleteLater()


def test_catalog_reads_once_until_file_changes(tmp_path, monkeypatch):
    from pathlib import Path
    from services.custom_equation_catalog import _load_state, _read_catalog
    path = tmp_path / "catalog.json"
    path.write_text('{"items": []}', encoding="utf-8")
    _read_catalog.cache_clear()
    reads = []
    original = Path.read_text
    def read(file, *args, **kwargs):
        if file == path:
            reads.append(file)
        return original(file, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", read)
    for _ in range(10):
        state = _load_state(path)
        state["items"].append("caller mutation")
    assert len(reads) == 1
    path.write_text('{"items": [{"name": "new"}]}', encoding="utf-8")
    assert _load_state(path)["items"] == [{"name": "new"}]
    assert len(reads) == 2
    path.unlink()
    assert _load_state(path)["items"] == []
