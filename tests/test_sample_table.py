"""Explicit row generation, validation, clipboard and persistence integration."""

import csv
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from source_behavior_fixtures import behavior_window  # noqa: F401
from test_sample_batch import _wait_batch
from ui_components.sample_naming import SampleNamingDialog, naming_snapshot
from ui_components.sample_table import SampleTableDialog


def _select(editor, key):
    row = next(row for row, field in enumerate(editor.fields) if field[0] == key)
    editor.fixed.item(row, 2).setCheckState(Qt.CheckState.Checked)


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
