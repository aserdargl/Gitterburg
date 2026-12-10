"""Factor controls for the experimental design workspace."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QDoubleValidator, QIntValidator
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox,
    QStyledItemDelegate,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.form_controls import KEEP_FORM_WIDTH
from ui_components.native_workbench import create_mode_stack
from ui_components.sample_batch_density import density_pair_keys
from ui_components.sample_batch_inputs import values_for_widget
from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.sample_batch_form import BatchInspector, copy_editor



class DoeSection(QFrame):
    def __init__(self, title, expanded=True):
        super().__init__()
        self.setObjectName("DoeSection")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self.heading = QPushButton(title)
        self.heading.setObjectName("DoeSectionHeader")
        self.heading.setProperty("_custom_ui_3d_enabled", False)
        self.heading.setAutoDefault(False)
        self.heading.setCheckable(True)
        self.heading.setFixedHeight(25)
        arrow_layout = QHBoxLayout(self.heading)
        arrow_layout.setContentsMargins(0, 0, 8, 0)
        arrow_layout.addStretch()
        arrow = QToolButton()
        arrow.setObjectName("DoeSectionArrow")
        arrow.setAutoRaise(True)
        arrow.setFixedSize(14, 18)
        arrow.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        arrow_layout.addWidget(arrow)
        self.heading.toggled.connect(
            lambda checked: arrow.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        )
        layout.addWidget(self.heading)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(4)
        layout.addWidget(content)
        self.heading.toggled.connect(content.setVisible)
        self.heading.setChecked(expanded)
        arrow.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        content.setVisible(expanded)


def _line(text):
    control = QLineEdit(text)
    control.setObjectName("DoeLevelEditor")
    _size_editor(control)
    return control


def _size_editor(control):
    control.setProperty(KEEP_FORM_WIDTH, True)
    control.setMinimumHeight(1)
    control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)


class _DoeValueMenu(QMenu):
    """Keep the list open while choosing multiple levels."""

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._toggle(self.actionAt(event.position().toPoint())):
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._toggle(self.activeAction()):
            return
        super().keyPressEvent(event)

    @staticmethod
    def _toggle(action):
        if action is None or not action.isEnabled() or not action.isCheckable():
            return False
        action.trigger()
        return True


class _DoeSelectedValue(QLabel):
    """A focusable value that stays in sync with its checkable menu action."""

    def __init__(self, action, translate, parent):
        super().__init__(parent)
        self.action = action
        self._remove_text = translate("Kaldır", "Remove")
        self.setObjectName("DoeSelectedValue")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setAccessibleName(action.text())
        self.setAccessibleDescription(translate(
            "Değeri kaldırmak için Delete veya Backspace tuşuna basın.",
            "Press Delete or Backspace to remove this value.",
        ))
        self.setToolTip(action.text())
        self.comma = QLabel(",", parent)
        self.comma.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.comma.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            if not event.isAutoRepeat():
                self.action.setChecked(False)
            event.accept()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
            self.parentWidget().move_focus(self, key)
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        self.setFocus(Qt.FocusReason.PopupFocusReason)
        menu = QMenu(self)
        menu.addAction(self._remove_text, lambda: self.action.setChecked(False))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()


class _DoeSelectedValues(QWidget):
    """Display checked menu actions as individually removable, wrapping values."""

    heightChanged = Signal(int)

    def __init__(self, factor):
        super().__init__()
        self._fallback_focus = factor.selection
        self._values = [_DoeSelectedValue(action, factor.t, self) for action in factor.menu.actions()]
        self._height = 0
        self.setCursor(Qt.CursorShape.IBeamCursor)
        for value in self._values:
            value.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.refresh()

    def mousePressEvent(self, event):
        selected = self._selected_values()
        if event.button() == Qt.MouseButton.LeftButton and selected:
            pos = event.position()
            # On a line, select the value to the left of the click, or the first.
            line = min(selected, key=lambda value: abs(value.geometry().center().y() - pos.y())).y()
            same_line = [value for value in selected if value.y() == line]
            target = next((value for value in reversed(same_line) if value.x() <= pos.x()), same_line[0])
            target.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def _selected_values(self):
        return [value for value in self._values if value.action.isChecked()]

    def move_focus(self, current, key):
        selected = self._selected_values()
        index = selected.index(current)
        destination = {
            Qt.Key.Key_Left: max(0, index - 1),
            Qt.Key.Key_Right: min(len(selected) - 1, index + 1),
            Qt.Key.Key_Home: 0,
            Qt.Key.Key_End: len(selected) - 1,
        }[key]
        selected[destination].setFocus(Qt.FocusReason.TabFocusReason)

    def refresh(self):
        selected = self._selected_values()
        previous = [value for value in self._values if not value.isHidden()]
        removed_index = next((i for i, value in enumerate(previous)
                              if value.hasFocus() and not value.action.isChecked()), None)
        for value in self._values:
            value.setVisible(value.action.isChecked())
            value.comma.hide()
        if removed_index is not None:
            focus = selected[min(removed_index, len(selected) - 1)] if selected else self._fallback_focus
            focus.setFocus(Qt.FocusReason.TabFocusReason)

        margin = 3
        metrics = self.fontMetrics()
        gap = metrics.horizontalAdvance(" ")
        line_height = metrics.lineSpacing() + 4
        available = max(1, self.width() - 2 * margin)
        x, y = margin, 0
        right = margin + available
        positions = []
        for index, value in enumerate(selected):
            comma_width = value.comma.sizeHint().width() if index + 1 < len(selected) else 0
            value.setText(value.action.text())
            width = value.sizeHint().width()
            value_metrics = value.fontMetrics()
            value_budget = available - comma_width
            if width > value_budget:
                text_width = max(0, value_metrics.horizontalAdvance(value.action.text()) - (width - value_budget))
                value.setText(value_metrics.elidedText(value.action.text(), Qt.TextElideMode.ElideRight, text_width))
                width = min(value_budget, value.sizeHint().width())
            if x > margin and x + width + comma_width > right:
                x, y = margin, y + line_height
            positions.append((value, x, y, width, comma_width))
            x += width + comma_width + gap
        text_height = y + line_height
        height = max(32, text_height + 2 * margin + 1)
        top = (height - text_height - 1) // 2
        for value, x, y, width, comma_width in positions:
            value.setGeometry(x, y + top, width, line_height)
            if comma_width:
                value.comma.setGeometry(x + width, y + top, comma_width, line_height)
                value.comma.show()
        if height != self._height:
            self._height = height
            self.heightChanged.emit(height)


class DoeFactor:
    def __init__(self, key, label, value, source, saved, t, changed):
        self.key, self.label, self.source = key, label, source
        self.t = t
        self.variable = QCheckBox()
        self.variable.setObjectName("DoeVariable")
        self.variable.setFixedSize(17, 17)
        self.variable.setAccessibleName(f"{t('Değişken', 'Variable')} - {label}")
        self.variable.setToolTip(t("Değişken", "Variable"))
        self._levels_seeded = saved.get("levels_seeded", bool(saved.get("vary")))
        self.choices = ([source.itemText(index) for index in range(source.count())]
                        if isinstance(source, QComboBox) else [])
        if isinstance(source, QCheckBox):
            self.choices = ["True", "False"]
        self.numeric = (isinstance(source, (QDoubleSpinBox, QSpinBox)) or
                        isinstance(source, QLineEdit) and isinstance(source.validator(), (QDoubleValidator, QIntValidator)))
        saved_fixed = saved.get("fixed", str(value) if saved.get("vary") else saved.get("text", str(value)))
        if isinstance(source, (QDoubleSpinBox, QSpinBox)):
            try:
                saved_fixed, = values_for_widget(source, str(saved_fixed), False)
            except ValueError:
                saved_fixed = value
        self.menu = None
        self.mode = None
        if self.choices:
            if str(saved_fixed) not in self.choices:
                saved_fixed = str(value) if str(value) in self.choices else self.choices[0]
            self.selection = QPushButton(label)
            self.selection.setObjectName("DoeParameterDropdown")
            self.selection.setAutoDefault(False)
            _size_editor(self.selection)
            self.menu = _DoeValueMenu(self.selection)
            self.selection.setMenu(self.menu)
            for option in self.choices:
                action = self.menu.addAction(option)
                action.setCheckable(True)
                action.toggled.connect(changed)
        else:
            self.selection = _line("")
            self.selection.setPlaceholderText("0.5, 1, 2.5" if self.numeric else t("Değerleri girin", "Enter values"))
            self.selection.textChanged.connect(changed)
            if self.numeric:
                self.mode = _NoScrollComboBox()
                self.mode.setObjectName("DoeLevelEditor")
                _size_editor(self.mode)
                self.mode.setMaximumWidth(140)
                self.mode.addItem(t("Alt / üst sınır", "Min / max"), "bounds")
                self.mode.addItem(t("Değer listesi", "Value list"), "list")
                self.first, self.last = _line(str(saved_fixed)), _line(str(saved_fixed))
                for control, name in ((self.first, t("Alt sınır", "Lower bound")),
                                      (self.last, t("Üst sınır", "Upper bound"))):
                    control.setAccessibleName(f"{label} - {name}")
                    control.textChanged.connect(changed)
                self.levels = self._row(self.mode, vertical=True)
                entries = create_mode_stack(self.levels, 0)
                entries.addWidget(self._row(self.first, self.last))
                entries.addWidget(self._row(self.selection))
                self.mode.currentIndexChanged.connect(entries.setCurrentIndex)
                self.mode.currentIndexChanged.connect(changed)
                self.levels.layout().setStretch(0, 1)
                self.levels.layout().addWidget(entries, 1)
            else:
                self.levels = self._row(self.selection)
        self.editor = copy_editor(source, label)
        self.fixed_changed = None
        self.set_fixed_text(saved_fixed, notify=False)
        if isinstance(self.editor, QComboBox):
            edited = self.editor.currentTextChanged
        elif isinstance(self.editor, QCheckBox):
            edited = self.editor.toggled
        elif isinstance(self.editor, (QDoubleSpinBox, QSpinBox)):
            edited = self.editor.valueChanged
        else:
            edited = self.editor.textChanged
        edited.connect(self._read_fixed_text)
        self.selection.setAccessibleName(f"{label} - {t('Değerler', 'Values')}")
        self.variable.toggled.connect(self._toggle_fixed)
        self.set_levels(self._saved_values(saved), saved.get("entry_mode"))
        self.variable.setChecked(bool(saved.get("vary")))
        self.variable.toggled.connect(changed)

    @staticmethod
    def _row(*controls, vertical=False):
        widget = QWidget()
        layout = QVBoxLayout(widget) if vertical else QHBoxLayout(widget)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(0 if vertical else 3)
        for control in controls:
            layout.addWidget(control, 1)
            if control.maximumWidth() == 140:
                layout.setAlignment(control, Qt.AlignmentFlag.AlignLeft)
        return widget

    def _saved_values(self, saved):
        values = saved.get("values")
        if values is not None:
            return [str(value) for value in values if str(value).strip()]
        if saved.get("vary"):
            try:
                return [str(value) for value in values_for_widget(self.source, saved.get("text", ""), True)]
            except ValueError:
                return [saved.get("text", "")]
        return []

    def _toggle_fixed(self, checked):
        self.editor.setEnabled(not checked)
        if not checked or self._levels_seeded:
            return
        self._levels_seeded = True
        if self.menu is not None:
            self.set_levels([self.fixed_text])
        elif self.mode is not None:
            self.first.setText(self.fixed_text)
            self.last.setText(self.fixed_text)

    def set_fixed_text(self, text, *, notify=True):
        self.fixed_text = str(text)
        with QSignalBlocker(self.editor):
            if isinstance(self.editor, QComboBox):
                self.editor.setCurrentText(self.fixed_text)
            elif isinstance(self.editor, QCheckBox):
                self.editor.setChecked(self.fixed_text.casefold() in ("true", "1"))
            elif isinstance(self.editor, QDoubleSpinBox):
                self.editor.setValue(float(text))
            elif isinstance(self.editor, QSpinBox):
                self.editor.setValue(int(float(text)))
            elif isinstance(self.editor, QPlainTextEdit):
                self.editor.setPlainText(self.fixed_text)
            else:
                self.editor.setText(self.fixed_text)
        if notify and self.fixed_changed is not None:
            self.fixed_changed()

    def _read_fixed_text(self, *_):
        if isinstance(self.editor, QComboBox):
            value = self.editor.currentText()
        elif isinstance(self.editor, QCheckBox):
            value = self.editor.isChecked()
        elif isinstance(self.editor, (QDoubleSpinBox, QSpinBox)):
            value = self.editor.value()
        elif isinstance(self.editor, QPlainTextEdit):
            value = self.editor.toPlainText()
        else:
            value = self.editor.text()
        self.fixed_text = str(value)
        if self.fixed_changed is not None:
            self.fixed_changed()

    def set_levels(self, values, mode=None):
        if self.menu is not None:
            selected = set(values)
            for action in self.menu.actions():
                action.setChecked(action.text() in selected)
            return
        self.selection.setText("; ".join(values))
        if self.mode is not None:
            self.mode.setCurrentIndex(int((mode or ("list" if values else "bounds")) == "list"))
            if values:
                self.first.setText(values[0])
                self.last.setText(values[-1])

    def raw_values(self):
        if self.menu is not None:
            return [action.text() for action in self.menu.actions() if action.isChecked()]
        if self.mode is not None and self.mode.currentData() == "bounds":
            return [self.first.text(), self.last.text()]
        text = self.selection.text().strip()
        separator = ";" if not self.numeric or ";" in text else ","
        return [part.strip() for part in text.split(separator) if part.strip()]

    def values(self):
        if not self.variable.isChecked():
            return values_for_widget(self.source, self.fixed_text, False)
        raw = self.raw_values()
        if self.numeric:
            raw = [text.replace(",", ".") for text in raw]
        values = tuple(dict.fromkeys(value for text in raw for value in values_for_widget(self.source, text, False)))
        if not values:
            raise ValueError(self.t("En az bir değer seçin.", "Select at least one value."))
        if self.mode is not None and self.mode.currentData() == "bounds" and (
            len(values) != 2 or values[0] >= values[1]
        ):
            raise ValueError(self.t("Üst sınır alt sınırdan büyük olmalı.", "The upper bound must exceed the lower bound."))
        return values

    def draft(self):
        return {"fixed": self.fixed_text,
                "vary": self.variable.isChecked(), "values": self.raw_values(),
                "levels_seeded": self._levels_seeded,
                "entry_mode": self.mode.currentData() if self.mode is not None else None}


class _DoeParameterDelegate(QStyledItemDelegate):
    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class SampleBatchParameters(QWidget):
    changed = Signal()
    fixedEdited = Signal(str)
    variableEdited = Signal(str, bool)

    def __init__(self, owner, fields, settings, turkish=False):
        super().__init__()
        self.t = lambda tr, en: tr if turkish else en
        self.factors = {}
        self._rows = {}
        self._restoring = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 4, 1, 0)
        layout.setSpacing(2)
        self.variables = self._table([self.t("Parametre", "Parameter"), self.t("Değerler", "Values")])
        self.variables.setObjectName("DoeVariables")
        self.variables.setItemDelegateForColumn(0, _DoeParameterDelegate(self.variables))
        self.variables.setMinimumWidth(220)
        self.variables.horizontalHeader().setMinimumSectionSize(48)
        saved_widths = settings.get("doe_variable_columns")
        self._restore_widths(self.variables, None if saved_widths == [76, 292] else saved_widths, (128, 240))

        pair = density_pair_keys(owner.current_mode) if owner is not None else ()
        keys = {field[0] for field in fields}
        self.density_keys = pair if all(key in keys for key in pair) else ()
        axes = settings.get("axes", {})
        self._expanded = settings.get("doe_sections", {})
        for key, label, value, source in fields:
            factor = DoeFactor(key, label, value, source, axes.get(key, {}), self.t, self._edited)
            self.factors[key] = factor
            row = self.variables.rowCount()
            self.variables.insertRow(row)
            self._rows[key] = row
            factor.fixed_changed = lambda key=key: self._fixed_edited(key)
            factor.variable.toggled.connect(lambda checked, key=key: self.variableEdited.emit(key, checked))
            if factor.menu is None:
                self.variables.setCellWidget(row, 1, factor.levels)
            else:
                parameter = factor._row(factor.selection)
                parameter.layout().setContentsMargins(1, 0, 1, 0)
                self.variables.setCellWidget(row, 0, parameter)
                levels = _DoeSelectedValues(factor)
                self.variables.setCellWidget(row, 1, levels)
                levels.heightChanged.connect(lambda height, row=row: self.variables.setRowHeight(row, height))
            self.variables.setRowHeight(row, 60 if factor.mode is not None else 32)
            self._set_label(key, label)
        self.inspector = BatchInspector(owner, self.factors, self._expanded)
        self.sections = self.inspector.sections
        self.groups = self.inspector.form
        layout.addWidget(self.inspector, 1)
        self._restoring = False
        self._edited()

    def _fixed_edited(self, key):
        self.fixedEdited.emit(key)
        self._edited()

    def show_derived_value(self, key, value):
        self.factors[key].set_fixed_text(f"{value:.6g}", notify=False)

    def set_density_source(self, keys, source):
        for key in keys:
            factor = self.factors[key]
            font = factor.editor.font()
            font.setItalic(key != source)
            factor.editor.setFont(font)
            factor.editor.setToolTip(
                self.t("Hesaplanan değer. Girdi olarak kullanmak için alanı düzenleyin.",
                       "Calculated value. Edit the field to make it the input.")
                if key != source else factor.source.toolTip())

    def add_section(self, title):
        section = DoeSection(title, self._expanded.get(title, True))
        self.sections[title] = section
        index = self.groups.count()
        if index and self.groups.itemAt(index - 1).spacerItem() is not None:
            index -= 1
        self.groups.insertWidget(index, section)
        return section

    @staticmethod
    def _table(headers):
        table = QTableWidget(0, len(headers))
        table.setObjectName("DoeFactors")
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setWordWrap(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(26)
        table.horizontalHeader().setFixedHeight(25)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        return table

    @staticmethod
    def _restore_widths(table, saved, defaults):
        saved = saved if isinstance(saved, list) else []
        for column, default in enumerate(defaults):
            width = saved[column] if column < len(saved) else default
            table.setColumnWidth(column, min(2000, width) if type(width) is int and width > 0 else default)

    def _set_label(self, key, label):
        variable_row = self._rows[key]
        item = QTableWidgetItem(label)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        item.setToolTip(label)
        factor = self.factors[key]
        if factor.menu is None:
            self.variables.setItem(variable_row, 0, item.clone())
        else:
            factor.selection.setText(label)
            factor.selection.setToolTip(label)
            factor.selection.setAccessibleName(f"{label} - {self.t('Değerler', 'Values')}")

    def add_variable(self, key, values=None):
        factor = self.factors[key]
        factor.variable.setChecked(True)
        if values is not None:
            factor.set_levels([str(value) for value in values])
        self._edited()

    def values(self, key):
        return self.factors[key].values()

    def set_labels(self, labels):
        for key, label in labels.items():
            if key in self.factors:
                self._set_label(key, label)

    def _edited(self, *_):
        if self._restoring:
            return
        self.inspector.refresh()
        for key, factor in self.factors.items():
            row = self._rows[key]
            visible = factor.variable.isChecked()
            self.variables.setRowHidden(row, not visible)
            if visible and factor.menu is not None:
                self.variables.cellWidget(row, 1).refresh()
        self.changed.emit()

    def settings(self):
        expanded = {
            title: section.isChecked() if isinstance(section, CollapsibleGroupBox) else section.heading.isChecked()
            for title, section in self.sections.items()
            if isinstance(section, (CollapsibleGroupBox, DoeSection))
        }
        return {"axes": {key: factor.draft() for key, factor in self.factors.items()},
                "doe_sections": expanded,
                "doe_variable_columns": [self.variables.columnWidth(column)
                                         for column in range(self.variables.columnCount())]}
