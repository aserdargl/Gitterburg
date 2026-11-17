"""Navigation refreshes preserve existing Qt models and document state."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QComboBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
from ui_components.mode_page_equation_mixin import ModePageEquationMixin
from ui_components.main_window_form_mixin import MainWindowFormMixin
from ui_components.inspector_typography import enforce_inspector_font, font_points


def test_unchanged_catalog_preserves_model_and_selection(qt_application):
    combo = QComboBox()
    combo.addItems(["Gyroid", "S. Diamond"])
    combo.setCurrentIndex(1)
    combo.setItemData(1, "user data", Qt.ItemDataRole.UserRole)
    resets = QSignalSpy(combo.model().modelReset)
    rows_removed = QSignalSpy(combo.model().rowsRemoved)
    changes = QSignalSpy(combo.currentIndexChanged)
    ModePageFieldsMixin._replace_combo_items(None, combo, ["Gyroid", "S. Diamond"])
    assert combo.currentText() == "S. Diamond"
    assert combo.currentData() == "user data"
    assert combo.property("structure_tooltip_bound") is True
    assert resets.count() == rows_removed.count() == changes.count() == 0
    combo.deleteLater()


def test_catalog_changes_and_explicit_default_still_apply(qt_application):
    combo = QComboBox()
    combo.addItems(["Gyroid", "Diamond"])
    combo.setCurrentIndex(1)
    changes = QSignalSpy(combo.currentIndexChanged)
    ModePageFieldsMixin._replace_combo_items(None, combo, ["Gyroid", "Diamond"], "Gyroid")
    assert combo.currentText() == "Gyroid"
    combo.blockSignals(True)
    ModePageFieldsMixin._replace_combo_items(None, combo, ["Diamond", "Primitive"])
    assert combo.currentText() == "Diamond"
    assert combo.signalsBlocked()
    assert changes.count() == 0
    combo.deleteLater()


def test_unchanged_equation_preserves_selection_and_document(qt_application):
    box = QPlainTextEdit()
    box.setPlainText("Gyroid\nEquation")
    cursor = box.textCursor()
    cursor.select(cursor.SelectionType.WordUnderCursor)
    box.setTextCursor(cursor)
    selected = box.textCursor().selectedText()
    revision = box.document().revision()
    changed = QSignalSpy(box.textChanged)
    ModePageEquationMixin._set_equation_text(None, box, "Gyroid\nEquation")
    assert changed.count() == 0
    assert box.document().revision() == revision
    assert box.textCursor().selectedText() == selected
    ModePageEquationMixin._set_equation_text(None, box, "Diamond")
    assert box.toPlainText() == "Diamond"
    assert changed.count() == 1
    box.deleteLater()


def test_navigation_does_not_undo_inspector_typography(qt_application):
    class Host(MainWindowFormMixin, QWidget):
        pass

    class StyleChanges(QObject):
        count = 0

        def eventFilter(self, watched, event):
            if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange):
                self.count += 1
            return False

    host = Host()
    button = QPushButton("Sandwich")
    QVBoxLayout(host).addWidget(button)
    host._normalize_button_layout()
    width = button.minimumWidth()
    enforce_inspector_font(button)
    host._normalize_button_layout()
    enforce_inspector_font(button)
    assert font_points(button) >= 10
    assert button.minimumWidth() == width
    style = button.styleSheet()
    changes = StyleChanges(button)
    button.installEventFilter(changes)
    for _ in range(3):
        host._normalize_button_layout()
        enforce_inspector_font(button)
    assert changes.count == 0
    assert button.styleSheet() == style
    assert font_points(button) >= 10
    host.deleteLater()


def test_structure_editor_refresh_keeps_enforced_font(qt_application):
    from ui_components.structure_equation_selection import sync_structure_equation_editor

    editor = QPlainTextEdit()
    font = editor.font()
    font.setPointSize(8)
    editor.setFont(font)
    sync_structure_equation_editor("Gyroid", editor)
    enforce_inspector_font(editor)
    before = editor.styleSheet()
    sync_structure_equation_editor("Gyroid", editor)
    assert editor.styleSheet() == before
    assert font_points(editor) >= 10
    editor.deleteLater()
