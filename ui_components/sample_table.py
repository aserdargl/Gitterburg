"""Explicit sample rows, captured from the active workspace's generated product."""

import csv
import io

from PyQt6.QtCore import QByteArray, Qt, pyqtSignal as Signal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QAbstractItemView, QHBoxLayout, QLabel, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from services.sample_batch import MAX_COMBINATIONS, SamplePlan
from ui_components.sample_batch_dialog import SampleBatchDialog
from ui_components.sample_batch_inputs import prepare_sample, values_for_widget
from ui_components.sample_naming import naming_context


class Spreadsheet(QTableWidget):
    error = Signal(str)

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
            self.setRowCount(max(self.rowCount(), row + len(rows)))
            for offset, values in enumerate(rows):
                for column, value in enumerate(values):
                    self.setItem(row + offset, col + column, QTableWidgetItem(value))
            return
        super().keyPressEvent(event)


class SampleTableEditor(QWidget):
    changed = Signal()

    def __init__(self, fields, settings, turkish=False):
        super().__init__()
        self.fields, self.keys = fields, []
        self.t = lambda tr, en: tr if turkish else en
        layout = QVBoxLayout(self)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(self.splitter)
        self.fixed = QTableWidget(len(fields), 3)
        self.fixed.setObjectName("NamingAvailable")
        self.fixed.setHorizontalHeaderLabels([self.t("Parametre", "Parameter"),
                                             self.t("Kaynak deger", "Source value"), self.t("Degistir", "Vary")])
        for row, (key, label, value, _) in enumerate(fields):
            for column, text in enumerate((label, str(value), "")):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if column == 2:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Unchecked)
                self.fixed.setItem(row, column, item)
        self.fixed.setColumnWidth(0, 220)
        self.fixed.setColumnWidth(1, 120)
        self.splitter.addWidget(self.fixed)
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
        self.table.setObjectName("SampleMatrix")
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        panel_layout.addWidget(self.table)
        self.splitter.addWidget(panel)
        self.splitter.setSizes([150, 210])
        if settings.get("row_splitter"):
            self.splitter.restoreState(QByteArray.fromBase64(settings["row_splitter"].encode("ascii")))
        self.fixed.itemChanged.connect(self._selection_changed)
        self.table.itemChanged.connect(lambda *_: self.changed.emit())
        self.add.clicked.connect(self.add_row)
        self.remove.clicked.connect(self.remove_rows)
        for column, width in enumerate(settings.get("widths", [])[:2]):
            if isinstance(width, int):
                self.fixed.setColumnWidth(column, max(60, min(2000, width)))
        if settings.get("source") == {key: value for key, _, value, _ in fields}:
            saved_rows = settings.get("sample_rows", [])[:MAX_COMBINATIONS]
            self.table.setRowCount(len(saved_rows) or 1)
            for row, (key, *_) in enumerate(fields):
                if key in settings.get("selected", []):
                    self.fixed.item(row, 2).setCheckState(Qt.CheckState.Checked)
            for row, values in enumerate(saved_rows):
                for col, key in enumerate(self.keys):
                    self.table.setItem(row, col, QTableWidgetItem(values.get(key, "")))
        for col, key in enumerate(self.keys):
            width = settings.get("sample_widths", {}).get(key)
            if isinstance(width, int):
                self.table.setColumnWidth(col, max(60, min(2000, width)))

    def _selection_changed(self, *_):
        previous = {key: [self.table.item(row, col).text() if self.table.item(row, col) else ""
                          for row in range(self.table.rowCount())] for col, key in enumerate(self.keys)}
        self.keys = [key for row, (key, *_) in enumerate(self.fields)
                     if self.fixed.item(row, 2).checkState() == Qt.CheckState.Checked]
        self.table.setColumnCount(len(self.keys))
        sources = {key: (label, value) for key, label, value, _ in self.fields}
        self.table.setHorizontalHeaderLabels([sources[key][0] for key in self.keys])
        for col, key in enumerate(self.keys):
            for row in range(self.table.rowCount()):
                text = previous[key][row] if key in previous else str(sources[key][1])
                self.table.setItem(row, col, QTableWidgetItem(text))
        self.changed.emit()

    def add_row(self):
        row = self.table.rowCount()
        if row >= MAX_COMBINATIONS:
            return
        self.table.insertRow(row)
        sources = {key: str(value) for key, _, value, _ in self.fields}
        for col, key in enumerate(self.keys):
            self.table.setItem(row, col, QTableWidgetItem(sources[key]))
        self.changed.emit()

    def remove_rows(self):
        rows = {index.row() for index in self.table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)
        self.changed.emit()

    def rows(self):
        if not self.keys:
            raise ValueError(self.t("Degisecek parametreleri secin.", "Select parameters to vary."))
        result = []
        base = {key: value for key, _, value, _ in self.fields}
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
        return (next(value for field_key, _, value, _ in self.fields if field_key == key),)

    def set_labels(self, labels):
        for row, (key, label, _, _) in enumerate(self.fields):
            self.fixed.item(row, 0).setText(labels.get(key, label))

    def settings(self):
        return {"row_splitter": bytes(self.splitter.saveState().toBase64()).decode("ascii"),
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
        return SampleTableEditor(self.fields, settings, self.tr_mode)

    def __init__(self, owner, rule, parent=None, embedded=False):
        super().__init__(owner, rule, parent, embedded)
        self.hint.setText(self.t("Son uretim parametreleri alindi. Degisecek sutunlari secin ve numune satirlarini doldurun.",
                                 "Last generation parameters captured. Select columns to vary and fill sample rows.")
                          if self.from_product else self.t("Aktif sekmenin parametreleri alindi. Degisecek sutunlari secin.",
                                                          "Active tab parameters captured. Select columns to vary."))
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
