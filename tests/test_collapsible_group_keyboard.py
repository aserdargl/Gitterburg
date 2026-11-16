import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QLineEdit, QWidget

from ui_components.collapsible_group_box import CollapsibleGroupBox


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
@pytest.mark.parametrize("editor_type", [QLineEdit, QDoubleSpinBox])
def test_enter_in_field_keeps_nested_sections_open(key, editor_type):
    app = QApplication.instance() or QApplication([])
    outer = CollapsibleGroupBox("Outer")
    inner = CollapsibleGroupBox("Parameters")
    editor = editor_type()
    inner.layout().addWidget(editor)
    outer.layout().addWidget(inner)
    outer.show()
    outer.activateWindow()
    editor.setFocus()
    app.processEvents()
    committed = []
    editor.editingFinished.connect(lambda: committed.append(True))
    try:
        QTest.keyClick(editor, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(editor, "42")
        QTest.keyClick(editor, key)
        assert outer.isChecked()
        assert inner.isChecked()
        assert editor.isVisible()
        assert editor.hasFocus()
        assert committed
        assert editor.text() == "42" if editor_type is QLineEdit else editor.value() == 42
    finally:
        outer.close()


@pytest.mark.parametrize("key", [Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_focused_header_can_still_toggle(key):
    app = QApplication.instance() or QApplication([])
    group = CollapsibleGroupBox("Parameters")
    group.layout().addWidget(QWidget())
    group.show()
    group.activateWindow()
    group.setFocus()
    app.processEvents()
    try:
        assert group.hasFocus()
        QTest.keyClick(group, key)
        assert not group.isChecked()
        QTest.keyClick(group, key)
        assert group.isChecked()
    finally:
        group.close()
