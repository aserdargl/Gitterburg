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


def test_minimum_font_rule_applies_to_declaration_only_styles(qt_application):
    root = QWidget()
    root.setStyleSheet("background: transparent;")
    child = QPushButton("Child", root)
    enforce_inspector_font(root)
    root.ensurePolished()
    child.ensurePolished()
    assert font_points(root) >= 10
    assert font_points(child) >= 10
    assert child.styleSheet() == ""
    root.deleteLater()


def test_font_rules_are_prepared_before_tree_polish(qt_application):
    from ui_components.inspector_typography import prepare_inspector_fonts

    root = QWidget()
    layout = QVBoxLayout(root)
    button = QPushButton("Small")
    button.setStyleSheet("QPushButton { font-size: 8pt; color: red; }")
    layout.addWidget(button)
    prepare_inspector_fonts(root)
    assert "font-size: 10pt" in button.styleSheet()
    assert "color: red" in button.styleSheet()
    before = button.styleSheet()
    enforce_inspector_font(root)
    enforce_inspector_font(button)
    assert button.styleSheet() == before
    assert font_points(button) >= 10
    root.deleteLater()


def test_inspector_group_is_styled_before_its_controls_are_added(qt_application):
    from ui_components.collapsible_group_box import create_collapsible_group_box

    root = QWidget()
    enforce_inspector_font(root)
    group = create_collapsible_group_box("Settings", root)
    style = group.styleSheet()
    assert "font-size: 10pt" in style

    group.layout().addWidget(QPushButton("Apply"))
    enforce_inspector_font(group)
    assert group.styleSheet() == style
    root.deleteLater()


def test_inspector_observes_new_controls_without_global_filter(qt_application, monkeypatch):
    from PySide6.QtTest import QTest
    from ui_components.inspector_control_heights import InspectorControlHeights

    root = QWidget()
    layout = QVBoxLayout(root)
    group = QWidget(root)
    group_layout = QVBoxLayout(group)
    layout.addWidget(group)
    enforcer = InspectorControlHeights(root, group)
    root.show()
    QTest.qWait(20)
    added = QPushButton("New")
    group_layout.addWidget(added)
    QTest.qWait(20)
    assert added.minimumHeight() == added.maximumHeight() == 25
    assert font_points(added) >= 10
    assert added in enforcer._watched_widgets

    visited = []
    sync_widget = enforcer._sync_widget

    def record_sync(widget):
        visited.append(widget)
        sync_widget(widget)

    monkeypatch.setattr(enforcer, "_sync_widget", record_sync)
    root.hide()
    root.show()
    QTest.qWait(20)
    assert not visited

    root.hide()
    added.setStyleSheet("QPushButton { font-size: 8pt; }")
    root.show()
    QTest.qWait(20)
    assert visited == [added]
    assert font_points(added) >= 10

    # Building another page must not pass its events through this inspector.
    unrelated = QWidget()
    other_button = QPushButton("Other", unrelated)
    other_button.setStyleSheet("font-size: 8pt;")
    QTest.qWait(20)
    assert other_button not in enforcer._watched_widgets
    root.hide()
    assert not enforcer.timer.isActive()
    root.deleteLater()
    unrelated.deleteLater()
