"""Explicit sample rows, captured from the active workspace's generated product."""

import csv
import io

from PySide6.QtCore import QByteArray, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from services.sample_batch import MAX_COMBINATIONS, SamplePlan
from ui_components.sample_batch_dialog import SampleBatchDialog
from ui_components.sample_batch_inputs import prepare_sample, values_for_widget
from ui_components.sample_batch_parameters import SampleChoiceDelegate
from ui_components.sample_naming import naming_context
from ui_components.sample_table_filter import SampleTableFilter


class Spreadsheet(QTableWidget):
    error = Signal(str)
    cellsPasted = Signal()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            ranges = self.selectedRanges()
            if ranges:
                area = ranges[0]
                stream = io.StringIO()
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerows([[self.item(row, col).text() if self.item(row, col) else ""
                                   for col in range(area.leftColumn(), area.rightColumn() + 1)]
                                  for row in range(area.topRow(), area.bottomRow() + 1)])
                QApplication.clipboard().setText(stream.getvalue())
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            rows = list(csv.reader(io.StringIO(QApplication.clipboard().text()), delimiter="\t"))
            row, col = max(0, self.currentRow()), max(0, self.currentColumn())
            if row + len(rows) > MAX_COMBINATIONS or any(col + len(values) > self.columnCount() for values in rows):
                self.error.emit("Pasted cells exceed the sample table limits.")
                return
            with QSignalBlocker(self):
                self.setRowCount(max(self.rowCount(), row + len(rows)))
                for offset, values in enumerate(rows):
                    for column, value in enumerate(values):
                        self.setItem(row + offset, col + column, QTableWidgetItem(value))
            self.cellsPasted.emit()
            return
        super().keyPressEvent(event)


class SampleTableEditor(QWidget):
    changed = Signal()

    def __init__(self, fields, settings, turkish=False, initial_keys=()):
        super().__init__()
        self.fields, self.keys = fields, []
        self.added_keys = set(settings.get("added", settings.get("selected", initial_keys)))
        self.t = lambda tr, en: tr if turkish else en
        layout = QVBoxLayout(self)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter)
        self.parameter_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.parameter_splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.parameter_splitter)
        available_layout = self._parameter_panel(self.t("1  Parametre ekle", "1  Add parameters"))
        self.available_filter = SampleTableFilter([self.t("Parametre", "Parameter"), self.t("Kaynak deger", "Source value")], turkish)
        available_layout.addWidget(self.available_filter)
        self.available = QTableWidget(len(fields), 3)
        self.available.setObjectName("NamingAvailable")
        self.available.setHorizontalHeaderLabels([self.t("Parametre", "Parameter"),
                                                  self.t("Kaynak deger", "Source value"), self.t("Ekle", "Add")])
        for row, (key, label, value, _) in enumerate(fields):
            for column, text in enumerate((label, str(value), "")):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if column == 2:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked if key in self.added_keys else Qt.CheckState.Unchecked)
                self.available.setItem(row, column, item)
        available_layout.addWidget(self.available)
        fixed_layout = self._parameter_panel(self.t("2  Eklenen parametreler", "2  Added parameters"))
        self.fixed_filter = SampleTableFilter([self.t("Parametre", "Parameter"), self.t("Deger", "Value")], turkish)
        fixed_layout.addWidget(self.fixed_filter)
        self.fixed = QTableWidget(len(fields), 3)
        self.fixed.setObjectName("NamingAvailable")
        self.fixed.setHorizontalHeaderLabels([self.t("Parametre", "Parameter"),
                                             self.t("Deger", "Value"), self.t("Degisken", "Vary")])
        self.fixed.setItemDelegate(SampleChoiceDelegate(self.fixed, {field[0]: field for field in fields}))
        for row, (key, label, value, _) in enumerate(fields):
            for column, text in enumerate((label, str(settings.get("fixed_values", {}).get(key, value)), "")):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if column == 1:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                if column == 2:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Unchecked)
                self.fixed.setItem(row, column, item)
            if isinstance(fields[row][3], QComboBox):
                self.fixed.openPersistentEditor(self.fixed.item(row, 1))
        fixed_layout.addWidget(self.fixed)
        self.remove_parameter = QPushButton(self.t("Parametreyi kaldir", "Remove parameter"))
        fixed_layout.addWidget(self.remove_parameter)
        variable_layout = self._parameter_panel(self.t("3  Degiskenler", "3  Variables"))
        self.variable_filter = SampleTableFilter([self.t("Parametre", "Parameter"), self.t("Numune degerleri", "Sample values")], turkish)
        variable_layout.addWidget(self.variable_filter)
        self.variables = QTableWidget(0, 2)
        self.variables.setObjectName("NamingAvailable")
        self.variables.setHorizontalHeaderLabels([self.t("Parametre", "Parameter"), self.t("Numune degerleri", "Sample values")])
        self.variables.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        variable_layout.addWidget(self.variables)
        self.to_fixed = QPushButton(self.t("Sabit yap", "Make fixed"))
        variable_layout.addWidget(self.to_fixed)
        for table in (self.available, self.fixed, self.variables):
            table.setMinimumSize(0, 88)
            table.setAlternatingRowColors(True)
            table.verticalHeader().hide()
            table.setColumnWidth(0, 135)
            table.setColumnWidth(1, 100)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            if table.columnCount() == 3:
                table.setColumnWidth(2, 55)
        self.parameter_splitter.setSizes([300, 360, 300])
        if settings.get("sample_parameter_splitter"):
            self.parameter_splitter.restoreState(QByteArray.fromBase64(settings["sample_parameter_splitter"].encode("ascii")))
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        actions = QHBoxLayout()
        actions.addWidget(QLabel(self.t("Her satir bir numunedir", "Each row is one sample")))
        actions.addStretch()
        self.add = QPushButton(self.t("+ Numune", "+ Sample"))
        self.remove = QPushButton(self.t("Satirlari sil", "Delete rows"))
        actions.addWidget(self.add)
        actions.addWidget(self.remove)
        panel_layout.addLayout(actions)
        self.table = Spreadsheet(1, 0)
        self.choice_delegate = SampleChoiceDelegate(self.table, {field[0]: field for field in fields},
                                                    column_keys=self.keys)
        self.table.setItemDelegate(self.choice_delegate)
        self.table.setObjectName("SampleMatrix")
        self.table.setMinimumHeight(88)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        panel_layout.addWidget(self.table)
        self.splitter.addWidget(panel)
        self.splitter.setSizes([150, 210])
        if settings.get("row_splitter"):
            self.splitter.restoreState(QByteArray.fromBase64(settings["row_splitter"].encode("ascii")))
        self.fixed.itemChanged.connect(self._selection_changed)
        self.table.itemChanged.connect(self._cell_changed)
        self.table.cellsPasted.connect(self._refresh_cells)
        self.add.clicked.connect(self.add_row)
        self.remove.clicked.connect(self.remove_rows)
        self.available.itemChanged.connect(self._available_changed)
        self.remove_parameter.clicked.connect(self._remove_parameter)
        self.to_fixed.clicked.connect(self._make_fixed)
        for control in (self.available_filter, self.fixed_filter, self.variable_filter):
            control.changed.connect(self.filter_rows)
        for column, width in enumerate(settings.get("widths", [])[:2]):
            if isinstance(width, int):
                self.fixed.setColumnWidth(column, max(60, min(2000, width)))
        if settings.get("source") == {key: value for key, _, value, _ in fields}:
            saved_rows = settings.get("sample_rows", [])[:MAX_COMBINATIONS]
            self.table.setRowCount(len(saved_rows) or 1)
            for row, (key, *_) in enumerate(fields):
                if key in settings.get("selected", []):
                    self.fixed.item(row, 2).setCheckState(Qt.CheckState.Checked)
            with QSignalBlocker(self.table):
                for row, values in enumerate(saved_rows):
                    for col, key in enumerate(self.keys):
                        self.table.setItem(row, col, QTableWidgetItem(values.get(key, "")))
        for col, key in enumerate(self.keys):
            width = settings.get("sample_widths", {}).get(key)
            if isinstance(width, int):
                self.table.setColumnWidth(col, max(60, min(2000, width)))
        self._refresh_cells()

    def _parameter_panel(self, title):
        panel = QWidget()
        panel.setMinimumWidth(0)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        heading = QLabel(title)
        heading.setObjectName("NamingSection")
        layout.addWidget(heading)
        self.parameter_splitter.addWidget(panel)
        return layout

    def _available_changed(self, item):
        if item.column() != 2:
            return
        row = item.row()
        key = self.fields[row][0]
        if item.checkState() == Qt.CheckState.Checked:
            self.added_keys.add(key)
        else:
            self.added_keys.discard(key)
            self.fixed.item(row, 2).setCheckState(Qt.CheckState.Unchecked)
        self.filter_rows()
        self.changed.emit()

    def _remove_parameter(self):
        row = self.fixed.currentRow()
        if row >= 0 and not self.fixed.isRowHidden(row):
            self.available.item(row, 2).setCheckState(Qt.CheckState.Unchecked)

    def _make_fixed(self):
        row = self.variables.currentRow()
        if row >= 0:
            key = self.variables.item(row, 0).data(Qt.ItemDataRole.UserRole)
            source_row = next(index for index, field in enumerate(self.fields) if field[0] == key)
            self.fixed.item(source_row, 2).setCheckState(Qt.CheckState.Unchecked)

    def filter_rows(self):
        for row, (key, label, value, _) in enumerate(self.fields):
            self.available.setRowHidden(row, not self.available_filter.matches([label, str(value)]))
            self.fixed.setRowHidden(row, key not in self.added_keys or not self.fixed_filter.matches(
                [self.fixed.item(row, 0).text(), self.fixed.item(row, 1).text()]))
        for row in range(self.variables.rowCount()):
            self.variables.setRowHidden(row, not self.variable_filter.matches(
                [self.variables.item(row, column).text() for column in range(2)]))

    def _refresh_variables(self):
        self.variables.setRowCount(len(self.keys))
        labels = {key: self.fixed.item(row, 0).text() for row, (key, *_) in enumerate(self.fields)}
        for row, key in enumerate(self.keys):
            label = QTableWidgetItem(labels[key])
            label.setData(Qt.ItemDataRole.UserRole, key)
            self.variables.setItem(row, 0, label)
            values = list(dict.fromkeys(self.table.item(sample, row).text()
                                       for sample in range(self.table.rowCount()) if self.table.item(sample, row)))
            item = QTableWidgetItem("; ".join(values))
            item.setToolTip(item.text())
            self.variables.setItem(row, 1, item)
        self.filter_rows()

    def _cell_changed(self, item):
        key = self.keys[item.column()]
        if isinstance(self.choice_delegate.sources[key][3], QComboBox):
            self.table.openPersistentEditor(item)
        self._refresh_variables()
        self.changed.emit()

    def _refresh_cells(self):
        for column, key in enumerate(self.keys):
            if isinstance(self.choice_delegate.sources[key][3], QComboBox):
                for row in range(self.table.rowCount()):
                    item = self.table.item(row, column)
                    if item is not None:
                        self.table.openPersistentEditor(item)
        self._refresh_variables()
        self.changed.emit()

    def _selection_changed(self, item):
        if item.column() == 2 and item.checkState() == Qt.CheckState.Checked:
            self.available.item(item.row(), 2).setCheckState(Qt.CheckState.Checked)
        new_keys = [key for row, (key, *_) in enumerate(self.fields)
                    if self.fixed.item(row, 2).checkState() == Qt.CheckState.Checked]
        if new_keys == self.keys:
            self.filter_rows()
            self.changed.emit()
            return
        previous = {key: [self.table.item(row, col).text() if self.table.item(row, col) else ""
                          for row in range(self.table.rowCount())] for col, key in enumerate(self.keys)}
        self.table.clearContents()
        self.keys[:] = new_keys
        self.table.setColumnCount(len(self.keys))
        sources = {key: (label, self.fixed.item(row, 1).text()) for row, (key, label, _, _) in enumerate(self.fields)}
        self.table.setHorizontalHeaderLabels([sources[key][0] for key in self.keys])
        with QSignalBlocker(self.table):
            for col, key in enumerate(self.keys):
                for row in range(self.table.rowCount()):
                    text = previous[key][row] if key in previous else str(sources[key][1])
                    self.table.setItem(row, col, QTableWidgetItem(text))
        self._refresh_cells()

    def add_row(self):
        row = self.table.rowCount()
        if row >= MAX_COMBINATIONS:
            return
        self.table.insertRow(row)
        sources = {key: self.fixed.item(index, 1).text() for index, (key, *_) in enumerate(self.fields)}
        with QSignalBlocker(self.table):
            for col, key in enumerate(self.keys):
                self.table.setItem(row, col, QTableWidgetItem(sources[key]))
        self._refresh_cells()

    def remove_rows(self):
        rows = {index.row() for index in self.table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)
        self._refresh_variables()
        self.changed.emit()

    def rows(self):
        if not self.keys:
            raise ValueError(self.t("Degisecek parametreleri secin.", "Select parameters to vary."))
        result = []
        base = {key: self.values(key)[0] for key, *_ in self.fields}
        sources = {key: (label, widget) for key, label, _, widget in self.fields}
        for row in range(self.table.rowCount()):
            values = dict(base)
            for col, key in enumerate(self.keys):
                label, widget = sources[key]
                item = self.table.item(row, col)
                text = item.text() if item else ""
                try:
                    if not text.strip():
                        raise ValueError("Fill the cell.")
                    values[key] = values_for_widget(widget, text, False)[0]
                except ValueError as error:
                    raise ValueError(f"{row + 1} / {label}: {error}") from error
            result.append(values)
        return result

    def values(self, key):
        row = next(row for row, field in enumerate(self.fields) if field[0] == key)
        _, _, value, widget = self.fields[row]
        if key in self.added_keys and key not in self.keys:
            return values_for_widget(widget, self.fixed.item(row, 1).text(), False)
        return (value,)

    def set_labels(self, labels):
        for row, (key, label, _, _) in enumerate(self.fields):
            self.available.item(row, 0).setText(labels.get(key, label))
            self.fixed.item(row, 0).setText(labels.get(key, label))
        self.table.setHorizontalHeaderLabels([labels.get(key, self.choice_delegate.sources[key][1]) for key in self.keys])
        self._refresh_variables()

    def settings(self):
        return {"row_splitter": bytes(self.splitter.saveState().toBase64()).decode("ascii"),
                "sample_parameter_splitter": bytes(self.parameter_splitter.saveState().toBase64()).decode("ascii"),
                "added": [key for key, *_ in self.fields if key in self.added_keys],
                "fixed_values": {key: self.fixed.item(row, 1).text() for row, (key, *_) in enumerate(self.fields)},
                "source": {key: value for key, _, value, _ in self.fields}, "selected": self.keys,
                "sample_widths": {key: self.table.columnWidth(col) for col, key in enumerate(self.keys)},
                "sample_rows": [{key: self.table.item(row, col).text() if self.table.item(row, col) else ""
                                 for col, key in enumerate(self.keys)} for row in range(self.table.rowCount())]}


class SampleTableDialog(SampleBatchDialog):
    settings_filename = "sample_table_settings.json"
    window_state_key = "SampleTableDialog"

    def _make_parameter_editor(self, settings):
        product = getattr(self.owner, "_sample_naming_product", None)
        snapshot = product[1] if product and product[1].get("context") == naming_context(self.owner) else None
        snapshot = getattr(self.owner, "_doe_parameter_snapshots", {}).get(naming_context(self.owner), snapshot)
        self.from_product = snapshot is not None
        values = snapshot["values"] if snapshot else {}
        self.fields = [(key, label, values.get(key, value), widget) for key, label, value, widget in self.fields]
        return SampleTableEditor(self.fields, settings, self.tr_mode,
                                 initial_keys=[field["key"] for field in self.rule.get("fields", [])])

    def _configure_dialog(self):
        self.splitter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.hint.setText(self.t("Son uretim parametreleri alindi. Parametre ekleyin, sabit degerleri girin ve degiskenleri secin.",
                                 "Last generation parameters captured. Add parameters, set fixed values and select variables.")
                          if self.from_product else self.t("Aktif sekmenin parametreleri alindi. Parametre ekleyin, sabit degerleri girin ve degiskenleri secin.",
                                                          "Active tab parameters captured. Add parameters, set fixed values and select variables."))
        self.start_button.setText(self.t("Calistir", "Run"))
        self.build_button.setText(self.t("Tabloyu dogrula", "Validate table"))
        self.matrix_heading.setText(self.t("Uretilecek numuneler", "Samples to generate"))
        self.parameter_editor.table.error.connect(self.status.setText)

    def build_matrix(self):
        valid = super().build_matrix()
        if valid:
            self.status.setText(self.t(f"{self.plan.count} numune hazir.", f"{self.plan.count} samples ready."))
        return valid

    def _build_plan(self, axes, extension, existing):
        if naming_context(self.owner) != self.context:
            raise ValueError("The active workspace changed. Reopen DoE for that workspace.")
        rows = self.parameter_editor.rows()
        rule = self.rule if self.rule.get("fields") else {"fields": [{"key": self.parameter_editor.keys[0]}]}
        plan = SamplePlan(axes, rule, extension, existing, rows=rows)
        plan.display_keys = list(self.parameter_editor.keys)
        self._requests = []
        for index in range(plan.count):
            try:
                self._requests.append(prepare_sample(self.owner, self.fields, plan.values(index),
                                                     self._mesh_value(), self.format.currentText()))
            except Exception as error:
                raise ValueError(f"Sample {index + 1}: {error}") from error
        return plan

    def _sample_inputs(self, index):
        return self._requests[index]

    def _set_running_controls(self, running):
        super()._set_running_controls(running)
        self.matrix.setEnabled(not running)
