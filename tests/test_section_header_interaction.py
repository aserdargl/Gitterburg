"""Interaction regressions for the shared inspector disclosure strip."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from constants import COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT
from ui_components.collapsible_group_box import CollapsibleGroupBox


def _group():
    app = QApplication.instance() or QApplication([])
    group = CollapsibleGroupBox("Sample and Boundary")
    group.layout().addWidget(QLabel("Radius"))
    group.resize(320, 120)
    group.show()
    app.processEvents()
    return app, group


def test_header_click_and_keyboard_preserve_content():
    """The full strip toggles, and keyboard reopening restores the controls."""
    app, group = _group()
    child = group.layout().itemAt(0).widget()
    QTest.mouseClick(group, Qt.MouseButton.LeftButton, pos=QPoint(280, 15))
    app.processEvents()
    assert not group.isChecked() and child.isHidden()
    assert group.height() == COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT
    QTest.keyClick(group, Qt.Key.Key_Space)
    app.processEvents()
    assert group.isChecked() and not child.isHidden()
    group.close()


def test_body_and_secondary_click_do_not_toggle():
    """Only the primary button within the header changes section state."""
    app, group = _group()
    QTest.mouseClick(group, Qt.MouseButton.RightButton, pos=QPoint(280, 15))
    QTest.mouseClick(group, Qt.MouseButton.LeftButton, pos=QPoint(280, 80))
    assert group.isChecked()
    group.close()


def test_hidden_fields_and_localized_title_survive_reopening():
    """Reopening a renamed section must not reveal conditionally hidden fields."""
    app, group = _group()
    child = group.layout().itemAt(0).widget()
    child.hide()
    group.setChecked(False)
    group.setTitle("Ornek ve Sinir")
    group.setChecked(True)
    assert child.isHidden()
    assert group.accessibleName() == "Ornek ve Sinir"
    assert group.title() == "v  Ornek ve Sinir"
    group.close()

