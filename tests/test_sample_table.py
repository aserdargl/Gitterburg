"""Explicit row generation, validation, clipboard and persistence integration."""

import csv
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from source_behavior_fixtures import behavior_window  # noqa: F401
from test_sample_batch import _wait_batch
from ui_components.sample_naming import SampleNamingDialog, naming_snapshot
from ui_components.sample_table import SampleTableDialog, SampleTableEditor


def _select(editor, key):
    row = next(row for row, field in enumerate(editor.fields) if field[0] == key)
    editor.fixed.item(row, 2).setCheckState(Qt.CheckState.Checked)


def test_sample_dropdown_edits_survive_paste_column_changes_and_restore(qt_application):
    source = QComboBox()
    source.addItems(["Gyroid", "Diamond", "Primitive"])
    source.setCurrentText("Diamond")
    numeric = QLineEdit("2")
    other = QComboBox()
    other.addItems(["Open", "Closed"])
    fields = [("size", "Size", "2", numeric), ("type", "Type", "Diamond", source),
              ("boundary", "Boundary", "Open", other)]
    editor = SampleTableEditor(fields, {})
    editor.show()
    _select(editor, "size")
    _select(editor, "type")
    _select(editor, "boundary")
    editor.add_row()
    changed = []
    editor.changed.connect(lambda: changed.append(True))

    def choose(row, column, text):
        combo = editor.table.cellWidget(row, column)
        assert isinstance(combo, QComboBox)
        combo.setCurrentText(text)
        combo.activated.emit(combo.currentIndex())
        assert editor.table.item(row, column).text() == text

    assert editor.table.cellWidget(0, 0) is None
    assert [editor.table.cellWidget(0, 1).itemText(i) for i in range(source.count())] == [
        source.itemText(i) for i in range(source.count())]
    choose(0, 1, "Gyroid")
    choose(1, 1, "Primitive")
    assert changed
    assert [row["type"] for row in editor.rows()] == ["Gyroid", "Primitive"]
    assert source.currentText() == "Diamond"

    editor.table.setCurrentCell(0, 1)
    QApplication.clipboard().setText("Diamond\tClosed\nGyroid\tOpen\nPrimitive\tClosed")
    QTest.keySequence(editor.table, QKeySequence.StandardKey.Paste)
    choose(2, 1, "Diamond")
    editor.fixed.item(0, 2).setCheckState(Qt.CheckState.Unchecked)
    assert editor.table.cellWidget(0, 0).currentText() == "Diamond"
    assert editor.table.cellWidget(0, 1).currentText() == "Closed"
    choose(1, 0, "Primitive")
    settings = editor.settings()
    restored = SampleTableEditor(fields, settings)
    assert restored.rows() == editor.rows()
    assert restored.table.cellWidget(1, 0).currentText() == "Primitive"
    assert restored.table.cellWidget(2, 1).currentText() == "Closed"
    editor.close()
    restored.close()


def test_three_parameter_columns_keep_fixed_and_variable_values_and_layout(qt_application):
    fields = [("size", "Size", "2", QLineEdit("2")),
              ("density", "Density", "30", QLineEdit("30")),
              ("height", "Height", "5", QLineEdit("5"))]
    editor = SampleTableEditor(fields, {})
    editor.resize(1000, 600)
    editor.show()
    QApplication.processEvents()
    assert editor.parameter_splitter.count() == 3
    assert editor.parameter_splitter.orientation() == Qt.Orientation.Horizontal
    assert all(editor.fixed.isRowHidden(row) for row in range(3))
    editor.available.item(0, 2).setCheckState(Qt.CheckState.Checked)
    editor.available.item(1, 2).setCheckState(Qt.CheckState.Checked)
    editor.fixed.item(1, 1).setText("45")
    _select(editor, "size")
    editor.add_row()
    editor.table.item(1, 0).setText("4")
    assert not editor.fixed.isRowHidden(0)
    assert not editor.fixed.isRowHidden(1)
    assert editor.fixed.isRowHidden(2)
    assert editor.variables.rowCount() == 1
    assert editor.variables.item(0, 0).text() == "Size"
    assert editor.variables.item(0, 1).text() == "2; 4"
    assert editor.rows() == [dict(size="2", density="45", height="5"),
                             dict(size="4", density="45", height="5")]
    editor.fixed_filter.search.setText("Density")
    assert editor.fixed.isRowHidden(0)
    assert editor.keys == ["size"]
    editor.fixed_filter.search.clear()
    editor.parameter_splitter.setSizes([220, 410, 330])
    QApplication.processEvents()
    sizes = editor.parameter_splitter.sizes()
    settings = editor.settings()
    restored = SampleTableEditor(fields, settings)
    restored.resize(editor.size())
    restored.show()
    QApplication.processEvents()
    assert restored.added_keys == {"size", "density"}
    assert restored.rows() == editor.rows()
    assert all(abs(a - b) <= 3 for a, b in zip(sizes, restored.parameter_splitter.sizes()))
    restored.variables.setCurrentCell(0, 0)
    restored.to_fixed.click()
    assert restored.variables.rowCount() == 0
    assert not restored.fixed.isRowHidden(0)
    restored.fixed.setCurrentCell(1, 0)
    restored.remove_parameter.click()
    assert restored.fixed.isRowHidden(1)
    assert restored.values("density") == ("30",)
    editor.close()
    restored.close()


def test_explicit_rows_export_without_cartesian_expansion(window, tmp_path):
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    for key, value in {"lx": "3", "ly": "3", "lz": "3", "cell": "1", "dens": "25"}.items():
        window.inputs[f"Normal_{key}"].setText(value)
    snapshot = naming_snapshot(window)
    window._sample_naming_product = (123, snapshot)
    window.inputs["Normal_lx"].setText("8")
    dialog = SampleTableDialog(window, {"fields": [{"key": "Normal_cell"}]})
    editor = dialog.parameter_editor
    _select(editor, "Normal_cell")
    _select(editor, "Normal_dens")
    editor.table.setCurrentCell(0, 0)
    QApplication.clipboard().setText("1\t20\n1.5\t30")
    QTest.keySequence(editor.table, QKeySequence.StandardKey.Paste)
    dialog.directory.setText(str(tmp_path / "samples"))
    dialog.mesh.setText("0.4")
    dialog.format.setCurrentText("STL")
    before = window._collect_project_input_values()
    assert dialog.build_matrix(), dialog.status.text()
    assert dialog.from_product
    assert dialog.plan.count == 2
    assert [(dialog.plan.values(row)["Normal_cell"], dialog.plan.values(row)["Normal_dens"])
            for row in range(2)] == [(1, 20), (1.5, 30)]
    assert dialog.plan.values(0)["Normal_lx"] == "3"
    assert window._collect_project_input_values() == before
    dialog.start_batch()
    _wait_batch(dialog)
    assert dialog._saved == 2, dialog.status.text()
    assert window._collect_project_input_values() == before
    with dialog.manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert [json.loads(record["Parameters"])["Normal_dens"] for record in records] == [20, 30]
    assert len(list((tmp_path / "samples").glob("*.stl"))) == 2
    dialog.resize(dialog.minimumWidth(), 650)
    dialog.show()
    QTest.qWait(20)
    editor.table.setColumnWidth(0, 180)
    dialog.reject()
    reopened = SampleTableDialog(window, dialog.rule)
    assert reopened.parameter_editor.table.rowCount() == 2
    assert reopened.parameter_editor.table.columnWidth(0) == 180
    assert reopened.size() == dialog.size()
    reopened.reject()


def test_invalid_cells_prevent_batch_and_doe_owns_third_tab(window, tmp_path):
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    root = SampleNamingDialog(window)
    root.tabs.setCurrentIndex(2)
    dialog = root.sample_table
    editor = dialog.parameter_editor
    _select(editor, "Normal_cell")
    editor.table.item(0, 0).setText("invalid")
    dialog.directory.setText(str(tmp_path))
    dialog.start_batch()
    assert not dialog._running
    assert not list(tmp_path.glob("batch_*.csv"))
    assert "Cell" in dialog.status.text() or "cell" in dialog.status.text()
    editor.table.item(0, 0).setText("1")
    assert dialog.build_matrix(), dialog.status.text()
    editor.table.item(0, 0).setText("2")
    assert dialog.plan is None
    root.tabs.setCurrentIndex(0)
    assert dialog.action_bar.isHidden()
    root.reject()
