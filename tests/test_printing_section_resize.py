import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QSizePolicy, QTreeWidget, QVBoxLayout, QWidget

from modules.printing.catalog import FDM_GCODE_WORKFLOW
from source_behavior_fixtures import behavior_window  # noqa: F401
from tests.qt_runtime_isolation import drain_qt_runtime
from ui_components import printing_section_resize
from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.orca_slicer_controls import OrcaSlicerControls


def test_printing_section_drag_keeps_content_accessible_and_restores_height(tmp_path, monkeypatch):
    path = tmp_path / "printing_inspector.ini"
    monkeypatch.setattr(printing_section_resize, "app_data_file", lambda *args, **kwargs: path)
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addStretch()

    def add_section(mode):
        group = CollapsibleGroupBox("Printer", window)
        group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        for index in range(5):
            group.layout().addWidget(QLabel(f"Setting {index + 1}"))
        group.setChecked(False)
        printing_section_resize.enable_printing_section_resize(mode, {"printer": group})
        layout.insertWidget(layout.count() - 1, group)
        group.setChecked(True)
        QApplication.processEvents()
        return group

    window.resize(385, 600)
    window.show()
    group = add_section("SLA")
    scroll = group.findChild(QScrollArea)
    grip = group.findChild(QWidget, "PrintingSectionResizeGrip")
    point = grip.rect().center()
    initial_height = scroll.height()
    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseMove(grip, point - QPoint(0, 32))
    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=point)
    QApplication.processEvents()
    saved_height = scroll.height()
    assert saved_height == initial_height - 32
    assert scroll.verticalScrollBar().maximum() > 0

    group.setChecked(False)
    assert not grip.isVisible()
    group.setChecked(True)
    assert grip.isVisible()
    assert scroll.height() == saved_height

    assert add_section("SLA").findChild(QScrollArea).height() == saved_height
    assert add_section("FDM").findChild(QScrollArea).height() == initial_height
    QTest.keyClick(grip, Qt.Key.Key_Down)
    assert scroll.height() == saved_height + 16


@pytest.mark.parametrize("mode", ["SLA", "FDM"])
def test_printing_inspector_resizes_every_section(window, mode, tmp_path, monkeypatch):
    path = tmp_path / "printing_inspector.ini"
    monkeypatch.setattr(printing_section_resize, "app_data_file", lambda *args, **kwargs: path)
    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    window.request_main_tab_switch(mode.lower())
    drain_qt_runtime()
    assert window.current_mode == mode and mode in window._created_mode_pages
    if mode == "FDM":
        tabs = window.sub_tab_bar
        tabs.setCurrentIndex(next(index for index in range(tabs.count()) if tabs.tabData(index) == FDM_GCODE_WORKFLOW))
    window.resize(window.minimumSize())
    drain_qt_runtime()
    meta = window.page_meta[mode]
    sections = {**meta["inspector_sections"], "objects": meta["inspector_footer"]}
    for name, group in sections.items():
        group.setChecked(True)
        QTest.qWait(100)
        grip = group.findChild(QWidget, "PrintingSectionResizeGrip")
        scroll = group.findChild(QScrollArea)
        tree = scroll.findChild(QTreeWidget) if name in {"plate", "objects"} else None
        assert grip.isEnabled() and grip.isVisible() and scroll.height() > 0, name
        height = scroll.height()
        tree_height = tree.height() if tree is not None else 0
        QTest.keyClick(grip, Qt.Key.Key_Down)
        QTest.qWait(30)
        assert scroll.height() == height + printing_section_resize.KEYBOARD_STEP, name
        if tree is not None:
            assert tree.height() == tree_height + printing_section_resize.KEYBOARD_STEP
    assert window.stacked_widget.currentWidget().grab().save(str(tmp_path / f"{mode}_resized.png"))
