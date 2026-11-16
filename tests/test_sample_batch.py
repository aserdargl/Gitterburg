"""Combination planning, non-destructive publication, and real sequential STL export."""

import csv
import json
from pathlib import Path
from time import monotonic, sleep

import pytest
from PySide6.QtTest import QTest

from services.sample_batch import SampleAxis, SamplePlan, parse_values, publish_sample
from source_behavior_fixtures import behavior_window  # noqa: F401


def test_cartesian_order_ranges_and_filename_collisions():
    assert parse_values("1:2:0.5", True, "float") == (1.0, 1.5, 2.0)
    assert parse_values("3:1:-1", True, "int") == (3, 2, 1)
    assert parse_values("20;30;20", True, "float") == (20.0, 30.0)
    for text in ("nan", "inf", "1:3:0", "1:3:-1"):
        with pytest.raises(ValueError):
            parse_values(text, True, "float")
    with pytest.raises(ValueError):
        parse_values("Unknown", True, choices=("Gyroid", "Diamond"))
    rule = {"fields": [{"key": "material"}, {"key": "cell"}]}
    plan = SamplePlan([SampleAxis("material", "Material", ("Gyroid", "Diamond")),
                       SampleAxis("cell", "Cell", (1, 2)), SampleAxis("density", "Density", (20, 30))],
                      rule, ".stl", existing=["Gyroid-1.stl"])
    assert plan.count == 8
    assert plan.values(0) == dict(material="Gyroid", cell=1, density=20)
    assert plan.values(1) == dict(material="Gyroid", cell=1, density=30)
    assert plan.filenames[:2] == ["Gyroid-1-02.stl", "Gyroid-1-03.stl"]
    assert len(set(plan.filenames)) == 8


def test_publication_never_overwrites_and_rolls_back_only_new_files(tmp_path):
    staging, output = tmp_path / "staging", tmp_path / "output"
    staging.mkdir()
    output.mkdir()
    (staging / "new.stl").write_bytes(b"new mesh")
    (staging / "existing.stl").write_bytes(b"replacement")
    (output / "existing.stl").write_bytes(b"original")
    with pytest.raises(FileExistsError):
        publish_sample(staging, output, [staging / "new.stl", staging / "existing.stl"])
    assert not (output / "new.stl").exists()
    assert (output / "existing.stl").read_bytes() == b"original"
    assert publish_sample(staging, output, [staging / "new.stl"]) == [str(output / "new.stl")]


def _set_axis(dialog, key, text, varying=True):
    editor = dialog.parameter_editor
    if varying:
        editor.add_variable(key, [part.strip() for part in text.split(";")])
        row = editor.variable_row(key)
        values = [part.strip() for part in text.split(";")]
        while len(values) > editor.value_columns:
            editor.add_value_column()
        for column in range(1, editor.value_columns + 1):
            editor.variables.item(row, column).setText(values[column - 1] if column <= len(values) else "")
    else:
        row = next(index for index, field in enumerate(dialog.fields) if field[0] == key)
        dialog.parameters.item(row, 1).setText(text)


def _wait_batch(dialog, seconds=60):
    deadline = monotonic() + seconds
    while dialog._running and monotonic() < deadline:
        QTest.qWait(20)
        sleep(0.01)
    if dialog._running:
        dialog.stop_batch()
        if dialog.worker is not None:
            dialog.worker.wait(30000)
        QTest.qWait(50)
        pytest.fail("Sequential sample generation timed out")


def test_value_columns_expand_three_by_three_to_nine_samples(window):
    from ui_components.sample_batch_dialog import SampleBatchDialog

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    rule = {"fields": [{"key": "Normal_dens"}, {"key": "Normal_cell"}]}
    dialog = SampleBatchDialog(window, rule)
    editor = dialog.parameter_editor
    while editor.variables.rowCount():
        editor.variables.setCurrentCell(0, 0)
        editor.move_selected_to_fixed()
    for key, values in (("Normal_dens", ["20", "30", "40"]), ("Normal_cell", ["1", "2", "3"])):
        fixed_row = next(row for row, field in enumerate(dialog.fields) if field[0] == key)
        editor.fixed.setCurrentCell(fixed_row, 0)
        editor.to_variable.click()
        assert editor.fixed.isRowHidden(fixed_row)
        row = editor.variable_row(key)
        for column, value in enumerate(values, start=1):
            editor.variables.item(row, column).setText(value)
    editor.add_column_button.click()
    assert editor.value_columns >= 4
    assert dialog.build_matrix(), dialog.status.text()
    assert dialog.plan.count == 9
    pairs = {(dialog.plan.values(row)["Normal_dens"], dialog.plan.values(row)["Normal_cell"])
             for row in range(dialog.plan.count)}
    assert pairs == {(density, cell) for density in (20, 30, 40) for cell in (1, 2, 3)}
    assert dialog.matrix_model.rowCount() == 9
    density_row = editor.variable_row("Normal_dens")
    editor.variables.item(density_row, 3).setText("")
    assert dialog.build_matrix() and dialog.plan.count == 6
    editor.variables.item(density_row, 3).setText("40")
    assert dialog.build_matrix() and dialog.plan.count == 9
    dialog.reject()
    reopened = SampleBatchDialog(window, rule)
    assert reopened.parameter_editor.values("Normal_dens") == (20.0, 30.0, 40.0)
    assert reopened.parameter_editor.value_columns == editor.value_columns
    reopened.reject()


def test_legacy_variable_lists_restore_as_individual_cells(window):
    from services.sample_naming import save_rule
    from services.app_data_paths import app_data_file
    from ui_components.sample_naming import naming_context
    from ui_components.sample_batch_dialog import SampleBatchDialog

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    save_rule(naming_context(window), {"axes": {
        "Normal_dens": {"vary": True, "text": "20; 30; 40; 50"},
        "Normal_cell": {"vary": False, "text": "2"}}}, app_data_file("sample_batch_settings.json"))
    dialog = SampleBatchDialog(window, {"fields": [{"key": "Normal_dens"}]})
    editor = dialog.parameter_editor
    assert editor.value_columns == 4
    assert editor.values("Normal_dens") == (20, 30, 40, 50)
    assert editor.values("Normal_cell") == (2,)
    row = editor.variable_row("Normal_dens")
    assert [editor.variables.item(row, column).text() for column in range(1, 5)] == ["20.0", "30.0", "40.0", "50.0"]
    editor.variables.setCurrentCell(row, 0)
    editor.to_fixed.click()
    assert editor.variable_row("Normal_dens") == -1
    assert dialog.build_matrix(), dialog.status.text()
    assert dialog.plan.count == 1
    dialog.reject()


@pytest.mark.parametrize("chunked", [False, True])
def test_real_batch_generates_all_combinations_and_restores_inputs(window, tmp_path, chunked):
    from ui_components.sample_batch_dialog import SampleBatchDialog
    from ui_components.sample_batch_inputs import prepare_sample
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    window.chunked_generation.button.setChecked(chunked)
    for key, value in {"lx": "3", "ly": "3", "lz": "3", "cell": "1", "dens": "25"}.items():
        window.inputs[f"Normal_{key}"].setText(value)
    window.inputs["Normal_type"].setCurrentText("Gyroid")
    rule = {"fields": [{"key": key} for key in ("Normal_type", "Normal_cell", "Normal_dens")]}
    dialog = SampleBatchDialog(window, rule)
    dialog.directory.setText(str(tmp_path / "samples"))
    dialog.mesh.setText("0.4")
    dialog.format.setCurrentText("STL")
    _set_axis(dialog, "Normal_cell", "1; 1.5")
    _set_axis(dialog, "Normal_dens", "20; 30")
    assert dialog.build_matrix(), dialog.status.text()
    assert dialog.plan.count == 4
    dialog.resize(760, 650)
    dialog.show()
    QTest.qWait(10)
    dialog.parameters.setColumnWidth(0, 230)
    dialog.splitter.setSizes([180, 200])
    original_inputs = window._collect_project_input_values()
    request, project = prepare_sample(window, dialog.fields, dialog.plan.values(0), 0.4, "STL")
    assert project is None
    assert request.values["mesh"] == 0.4
    assert request.values[STREAMED_GENERATION_REQUESTED_KEY] is chunked
    assert window._collect_project_input_values() == original_inputs
    names = list(dialog.plan.filenames)
    dialog.start_batch()
    _wait_batch(dialog)
    assert dialog._saved == 4, dialog.status.text()
    assert dialog.progress.value() == 4
    for filename in names:
        assert (tmp_path / "samples" / filename).stat().st_size > 84
    with dialog.manifest_path.open(encoding="utf-8-sig", newline="") as manifest:
        records = list(csv.DictReader(manifest))
    assert [record["Status"] for record in records] == ["Saved"] * 4
    assert {json.loads(record["Parameters"])["Normal_cell"] for record in records} == {1, 1.5}
    assert window._collect_project_input_values() == original_inputs
    # Existing output names are shown with suffixes before the next run starts.
    assert dialog.build_matrix()
    assert all(filename not in names for filename in dialog.plan.filenames)
    saved_size = dialog.size()
    dialog.reject()
    reopened = SampleBatchDialog(window, rule)
    assert reopened.size() == saved_size
    assert reopened.parameters.columnWidth(0) == 230
    assert float(reopened.mesh.text()) == 0.4
    assert reopened.directory.text() == str(tmp_path / "samples")
    assert reopened.build_matrix(), reopened.status.text()
    assert reopened.plan.count == 4
    reopened.reject()
    window.chunked_generation.button.setChecked(False)


@pytest.mark.parametrize("outcome", ["failure", "cancel", "close_tabs"])
def test_batch_stops_on_failure_or_cancellation(window, tmp_path, monkeypatch, outcome):
    from threading import Event
    from types import SimpleNamespace
    from services.generation_worker import ModelGenerationWorker
    from services.result import Result
    from ui_components.sample_batch_dialog import SampleBatchDialog

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    entered = Event()
    calls = []

    class Generator:
        def generate(self, mode, values, mesh, budget, cancel, preview, reporter):
            calls.append(values)
            entered.set()
            if outcome in {"cancel", "close_tabs"}:
                while not cancel():
                    sleep(0.002)
            return Result.fail("Controlled test failure")

        def current_stage(self):
            return "test generation"

    factory = SimpleNamespace(create_generation_worker=lambda request: ModelGenerationWorker(
        request, Generator(), SimpleNamespace(configure=lambda profile: None)))
    monkeypatch.setattr(window, "worker_factory", factory)
    root = None
    if outcome == "close_tabs":
        from ui_components.sample_naming import SampleNamingDialog
        root = SampleNamingDialog(window)
        root.add_field("Normal_cell")
        root.show()
        root.open_batch()
        dialog = root.batch
    else:
        dialog = SampleBatchDialog(window, {"fields": [{"key": "Normal_cell"}]})
    dialog.directory.setText(str(tmp_path))
    _set_axis(dialog, "Normal_cell", "1; 2")
    dialog.start_batch()
    deadline = monotonic() + 5
    while not entered.is_set() and monotonic() < deadline:
        QTest.qWait(10)
        sleep(0.01)
    assert entered.is_set(), dialog.status.text()
    if outcome == "cancel":
        dialog.stop_batch()
    elif outcome == "close_tabs":
        assert not root.tabs.isTabEnabled(0)
        root.reject()
    _wait_batch(dialog)
    assert len(calls) == 1
    assert dialog._saved == 0
    assert not list(tmp_path.glob("*.stl"))
    with dialog.manifest_path.open(encoding="utf-8-sig", newline="") as manifest:
        records = list(csv.DictReader(manifest))
    assert records[0]["Status"] == ("Failed" if outcome == "failure" else "Cancelled")
    if root is not None:
        assert not root.isVisible()
    dialog.reject()


def test_mesh_plain_input_rejects_invalid_values_and_can_close(window):
    from PySide6.QtWidgets import QLineEdit
    from ui_components.sample_batch_dialog import SampleBatchDialog

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    dialog = SampleBatchDialog(window, {"fields": [{"key": "Normal_cell"}]})
    assert isinstance(dialog.mesh, QLineEdit)
    dialog.mesh.setText("0.25")
    assert dialog.build_matrix(), dialog.status.text()
    for text in ("", "0", "-1", "nan", "inf", "1001"):
        dialog.mesh.setText(text)
        assert not dialog.build_matrix()
        assert not dialog.start_button.isEnabled()
    dialog.reject()
    reopened = SampleBatchDialog(window, {"fields": [{"key": "Normal_cell"}]})
    assert float(reopened.mesh.text()) == 0.25
    reopened.reject()
