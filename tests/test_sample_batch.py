"""Combination planning, non-destructive publication, and real sequential STL export."""

import csv
import json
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


def test_doe_slicer_exports_separate_framed_groups_with_per_sample_counts(window, tmp_path, monkeypatch):
    from xml.etree import ElementTree
    from zipfile import ZipFile

    import pyvista as pv
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QPushButton

    from services.three_mf_package_constants import THREE_MF_MODEL_PATH
    from ui_components.doe_slicer_dialog import DoeSlicerDialog
    from ui_components.sample_batch_dialog import SampleBatchDialog

    box = pv.Box(bounds=(11, 21, -13, -5, -4, 1)).triangulate()
    destination = tmp_path / "plate.3mf"
    manifest_path = tmp_path / "batch.csv"
    with manifest_path.open("w", newline="", encoding="utf-8-sig") as manifest:
        records = csv.writer(manifest)
        records.writerow(["Filename", "Status", "Files"])
        for name in ("Gyroid.stl", "Diamond.stl"):
            box.save(tmp_path / name)
            records.writerow([name, "Saved", json.dumps([f"moved/{name}"])])
        records.writerow(["Failed.stl", "Failed", "[]"])
    monkeypatch.setattr("services.file_dialog_history.get_open_file_name", lambda *_: str(manifest_path))
    monkeypatch.setattr("ui_components.doe_slicer_dialog.get_save_file_name", lambda *_: str(destination))
    launched = []
    monkeypatch.setattr("ui_components.doe_slicer_dialog.open_doe_plate", lambda _, path: launched.append(path) or True)
    batch = SampleBatchDialog(window, {})
    batch.tr_mode = False
    original_exec = DoeSlicerDialog.exec

    def choose_quantities(dialog):
        assert [stepper.value() for stepper in dialog.quantities] == [1, 1]
        dialog.quantities[0].setValue(3)
        dialog.quantities[1].setValue(5)
        send = next(button for button in dialog.findChildren(QPushButton) if button.text() == "Save and open")
        QTimer.singleShot(0, send.click)
        return original_exec(dialog)

    monkeypatch.setattr(DoeSlicerDialog, "exec", choose_quantities)
    try:
        batch.slicer_button.click()
        deadline = monotonic() + 10
        while not launched and monotonic() < deadline:
            QTest.qWait(20)
        assert launched == [destination], batch.status.text()
        with ZipFile(destination) as package:
            root = ElementTree.fromstring(package.read(THREE_MF_MODEL_PATH))
        objects = {item.get("id"): item for item in root.findall("./{*}resources/{*}object")}
        items = root.findall("./{*}build/{*}item")
        bounds = []

        def offset(item):
            return tuple(map(float, item.get("transform").split()[-3:]))

        for item, name, count in zip(items, ("Gyroid", "Diamond"), (3, 5), strict=True):
            group = objects[item.get("objectid")]
            assert group.get("name") == name
            vertices = [tuple(float(vertex.get(axis)) for axis in "xyz")
                        for vertex in group.findall("./{*}mesh/{*}vertices/{*}vertex")]
            faces = [tuple(int(face.get(f"v{i}")) for i in (1, 2, 3))
                     for face in group.findall("./{*}mesh/{*}triangles/{*}triangle")]
            assert len(vertices) == 16 + 8 * count
            assert len(faces) == 32 + 12 * count
            width = max(x for x, _, _ in vertices[:16])
            depth = max(y for _, y, _ in vertices[:16])
            assert max(z for _, _, z in vertices[:16]) == 0.6
            assert all(0 <= index < 16 for face in faces[:32] for index in face)
            minima = set()
            for copy in range(count):
                start = 16 + 8 * copy
                xs, ys, zs = zip(*vertices[start:start + 8])
                assert 0 < min(xs) < max(xs) < width
                assert 0 < min(ys) < max(ys) < depth
                assert (min(zs), max(zs)) == (0, 5)
                minima.add((min(xs), min(ys)))
                assert all(start <= index < start + 8 for face in faces[32 + 12 * copy:44 + 12 * copy] for index in face)
            assert len(minima) == count
            x, y, _ = offset(item)
            bounds.append((x, y, x + width, y + depth))
        left, right = bounds
        assert left[2] < right[0] or right[2] < left[0] or left[3] < right[1] or right[3] < left[1]
    finally:
        batch.reject()


def _set_axis(dialog, key, text):
    dialog.parameter_editor.add_variable(key, [part.strip() for part in text.split(";")])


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


def test_doe_workspace_selectors_open_as_tab_height_dropdowns(window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from ui_components.navigation_constants import MAIN_MODE_TAB_HEIGHT
    from ui_components.sample_naming import SampleNamingDialog

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    root = SampleNamingDialog(window)
    try:
        root.open_batch()
        root.show()
        inspector = root.batch.parameter_editor.inspector
        assert inspector.copies[window.page_meta["Normal"]["title"]].isHidden()
        selector_row = root.batch_main_tab.parentWidget()
        assert inspector.isAncestorOf(selector_row)
        for index, combo in enumerate((root.batch_main_tab, root.batch_sub_tab)):
            assert selector_row.layout().itemAt(index).widget() is combo
            assert combo.height() == MAIN_MODE_TAB_HEIGHT
            assert combo.accessibleName()
            QTest.mouseClick(combo, Qt.MouseButton.LeftButton, pos=combo.rect().center())
            assert combo.view().isVisible()
            combo.hidePopup()
        footer = root.batch.parameter_editor.layout().itemAt(1).layout()
        assert [footer.itemAt(index).widget() for index in range(1, footer.count())] == [
            root.batch.format, root.batch.auto_mesh, root.batch.mesh_quality, root.batch.build_button,
        ]
        assert root.rename_button.parentWidget() is root.batch.matrix_heading
        root.batch_main_tab.setCurrentIndex(root.batch_main_tab.findData("tpms"))
        root.batch_sub_tab.setCurrentIndex(root.batch_sub_tab.findData("Gradient"))
        QTest.qWait(10)
        assert root.batch.context == "tpms/Gradient"
        assert root.batch.parameter_editor.inspector.isAncestorOf(root.batch_main_tab)
        assert root.batch.parameter_editor.inspector.isAncestorOf(root.batch_sub_tab)
        assert root.rename_button.parentWidget() is root.batch.matrix_heading
    finally:
        root.reject()
        root.deleteLater()


@pytest.mark.parametrize("chunked", [False, True])
def test_doe_selects_workspace_and_exports_its_samples(window, tmp_path, chunked):
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
    from services.sample_naming import save_rule
    from ui_components.sample_naming import SampleNamingDialog

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    original_chunked = window.chunked_generation.button.isChecked()
    window.chunked_generation.button.setChecked(chunked)
    rule = {"fields": [{"key": "g_cell", "label": "Pitch"}], "labels": True}
    save_rule("tpms/Gradient", rule)
    root = SampleNamingDialog(window)
    try:
        root.open_batch()
        assert root.batch.context == "lattice/Normal"
        root.batch.auto_mesh.setChecked(False)
        root.batch.mesh.setText("0.6")
        assert root.batch_main_tab.findData("mesh") == -1
        root.batch_main_tab.setCurrentIndex(root.batch_main_tab.findData("tpms"))
        assert root.batch.context == "tpms/Normal"
        assert root.batch_sub_tab.findData("Stochastic Foam") == -1
        root.batch_sub_tab.setCurrentIndex(root.batch_sub_tab.findData("Gradient"))
        batch = root.batch
        assert batch.context == "tpms/Gradient"
        assert batch.rule == rule
        assert batch.plan is None
        assert not batch.start_button.isEnabled()
        for axis in ("lx", "ly", "lz"):
            batch.parameter_editor.factors[f"Gradient_{axis}"].set_fixed_text("4")
        batch.parameter_editor.factors["g_cell"].set_fixed_text("1")
        batch.auto_mesh.setChecked(False)
        batch.mesh.setText("0.3")
        batch.format.setCurrentText("STL")
        batch.directory.setText(str(tmp_path / "samples_x"))
        assert batch.build_matrix(), batch.status.text()
        request, project = batch._sample_inputs(0)
        assert project is None
        assert request.mode == "Gradient"
        assert request.values["lattice_family"] == "tpms"
        assert request.values[STREAMED_GENERATION_REQUESTED_KEY] is chunked
        assert request.naming_snapshot["context"] == "tpms/Gradient"
        batch.start_batch()
        assert not root.batch_main_tab.isEnabled()
        assert not root.batch_sub_tab.isEnabled()
        _wait_batch(batch)
        assert batch._saved == 1, batch.status.text()
        assert (batch.output_directory / "Pitch=1.stl").stat().st_size > 84
        assert root.batch_main_tab.isEnabled()
        assert root.batch_sub_tab.isEnabled()
        root.batch_main_tab.setCurrentIndex(root.batch_main_tab.findData("lattice"))
        root.batch_sub_tab.setCurrentIndex(root.batch_sub_tab.findData("Normal"))
        assert root.batch.context == "lattice/Normal"
        assert root.batch.mesh.text() == "0.6"
        assert root.batch.plan is None
    finally:
        root.reject()
        root.deleteLater()
        window.chunked_generation.button.setChecked(original_chunked)


def test_doe_sections_follow_morph_inspector_and_checks_control_variables(window, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    rule = {"fields": [{"key": f"{MORPH_MODE}_cell"}, {"key": "morph_blend_mode"}]}
    dialog = SampleBatchDialog(window, rule)
    try:
        dialog.show()
        parameters = dialog.parameter_editor
        assert list(parameters.sections)[:3] == ["Structure", "Sample and Boundary", "Morphing"]
        material = parameters.factors["morph_material_1"]
        cell = parameters.factors[f"{MORPH_MODE}_cell"]
        length = parameters.factors[f"{MORPH_MODE}_lx"]
        phase = parameters.factors["morph_phase_x"]
        structure = parameters.sections["Structure"]
        assert structure.isAncestorOf(material.editor)
        assert structure.isAncestorOf(cell.editor)
        assert parameters.sections["Sample and Boundary"].isAncestorOf(length.editor)
        assert parameters.sections["Morphing"].isAncestorOf(phase.editor)
        assert material.variable.x() < material.editor.x()
        assert material.editor.mapTo(structure, material.editor.rect().topLeft()).y() < cell.editor.mapTo(
            structure, cell.editor.rect().topLeft()).y()
        old_value = window.inputs[cell.key].text()
        cell.editor.setText("5")
        assert cell.fixed_text == "5"
        assert window.inputs[cell.key].text() == old_value
        variable_row = parameters._rows[material.key]
        assert parameters.variables.isRowHidden(variable_row)
        QTest.mouseClick(material.variable, Qt.MouseButton.LeftButton)
        assert not parameters.variables.isRowHidden(variable_row)
        assert material.raw_values() == [material.fixed_text]
        QTest.mouseClick(material.variable, Qt.MouseButton.LeftButton)
        assert parameters.variables.isRowHidden(variable_row)
    finally:
        dialog.reject()


def test_doe_morph_restores_previous_dimensions_disclosure(window, tmp_path, monkeypatch):
    from services.sample_naming import save_rule
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog
    from ui_components.sample_naming import naming_context

    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    settings = tmp_path / "batch_settings.json"
    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda _name: settings)
    save_rule(naming_context(window), {"doe_sections": {"Dimensions": False, "Structure": True}}, settings)
    dialog = SampleBatchDialog(window, {})
    try:
        sections = dialog.parameter_editor.sections
        assert sections["Structure"].isChecked()
        assert not sections["Sample and Boundary"].isChecked()
        assert sections["Morphing"].isChecked()
    finally:
        dialog.reject()


def test_parameter_dropdown_wraps_removable_values_and_persists_selection(window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMenu
    from ui_components.sample_batch_parameters import SampleBatchParameters
    from ui_components.sample_naming_styles import doe_stylesheet

    source = QComboBox()
    source.addItems(["BCC", "FCC", "Diamond", "Gyroid", "Hex"])
    fields = [("form", "Truss Lattice", "BCC", source)]
    editor = SampleBatchParameters(None, fields, {})
    editor.setObjectName("DoePage")
    editor.setStyleSheet(doe_stylesheet())
    table = editor.variables
    try:
        editor.resize(830, 400)
        editor.show()
        table.show()
        factor = editor.factors["form"]
        factor.variable.setChecked(True)
        button = factor.selection
        assert table.cellWidget(0, 0).layout().itemAt(0).widget() is button
        assert button.text() == "Truss Lattice"
        cell = table.cellWidget(0, 1)

        def visible_labels():
            return [item for item in cell.findChildren(QLabel, "DoeSelectedValue") if item.isVisible()]

        QTest.qWait(10)
        assert [item.text() for item in visible_labels()] == ["BCC"]
        menu = button.menu()
        menu.popup(button.mapToGlobal(button.rect().bottomLeft()))
        QTest.qWait(10)
        bcc, fcc, diamond, gyroid, hexagonal = menu.actions()
        assert bcc.isChecked() and not fcc.isChecked() and not diamond.isChecked()
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(fcc).center())
        assert fcc.isChecked() and menu.isVisible()
        assert [item.text() for item in visible_labels()] == ["BCC", "FCC"]
        menu.setActiveAction(diamond)
        QTest.keyClick(menu, Qt.Key.Key_Space)
        assert diamond.isChecked()
        gyroid.setChecked(True)
        hexagonal.setChecked(True)
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        assert not menu.isVisible()
        labels = visible_labels()
        assert [item.text() for item in labels] == ["BCC", "FCC", "Diamond", "Gyroid", "Hex"]
        assert len([item for item in cell.findChildren(QLabel) if item.isVisible() and item.text() == ","]) == 4
        assert len({item.y() for item in labels}) == 1
        parameter_cell = table.cellWidget(0, 0)
        for width in (200, 80):
            table.setColumnWidth(0, width)
            QTest.qWait(10)
            assert parameter_cell.geometry() == table.visualRect(table.model().index(0, 0))
            assert button.x() == 1
            assert button.height() == parameter_cell.height()
            assert button.width() == parameter_cell.width() - 2
            assert width - button.width() == 3
        table.setColumnWidth(1, 114)
        QTest.qWait(10)
        assert labels[-1].y() > labels[0].y()
        assert table.rowHeight(0) > 32
        handle = table.windowHandle()
        QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=labels[0].mapTo(table, labels[0].rect().center()))
        assert bcc.isChecked() and labels[0].hasFocus()
        QTest.keyClick(handle, Qt.Key.Key_Delete)
        assert not bcc.isChecked() and fcc.isChecked()
        assert labels[1].hasFocus()
        QTest.keyClick(handle, Qt.Key.Key_End)
        assert labels[-1].hasFocus()
        QTest.keyClick(handle, Qt.Key.Key_Home)
        assert labels[1].hasFocus()
        QTest.keyClick(handle, Qt.Key.Key_Backspace)
        assert not fcc.isChecked() and diamond.isChecked()
        pos = labels[2].rect().center()
        QApplication.sendEvent(labels[2], QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, pos, labels[2].mapToGlobal(pos),
        ))
        remove_menu = QApplication.activePopupWidget()
        assert isinstance(remove_menu, QMenu)
        remove = remove_menu.actions()[0]
        assert remove.text() == "Remove"
        QTest.mouseClick(remove_menu, Qt.MouseButton.LeftButton, pos=remove_menu.actionGeometry(remove).center())
        assert not diamond.isChecked() and gyroid.isChecked()
        menu.popup(button.mapToGlobal(button.rect().bottomLeft()))
        QTest.qWait(10)
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(gyroid).center())
        assert not gyroid.isChecked()
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        assert [item.text() for item in visible_labels()] == ["Hex"]
        table.activateWindow()
        QTest.qWait(10)
        trailing_space = labels[-1].geometry().center()
        trailing_space.setX(cell.width() - 8)
        QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=cell.mapTo(table, trailing_space))
        assert labels[-1].hasFocus()
        QTest.keyClick(handle, Qt.Key.Key_Backspace)
        assert not hexagonal.isChecked() and not visible_labels()
        hexagonal.setChecked(True)
        table.setColumnWidth(1, 250)
        QTest.qWait(10)
        assert table.rowHeight(0) == 32

        restored = SampleBatchParameters(None, fields, editor.settings())
        try:
            assert restored.values("form") == ("Hex",)
            assert [action.text() for action in restored.factors["form"].menu.actions() if action.isChecked()] == ["Hex"]
        finally:
            restored.variables.deleteLater()
            restored.deleteLater()
    finally:
        table.close()
        table.deleteLater()
        editor.deleteLater()


def test_value_lists_expand_three_by_three_to_nine_samples(window):
    from ui_components.sample_batch_dialog import SampleBatchDialog

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    rule = {"fields": [{"key": "Normal_dens"}, {"key": "Normal_cell"}]}
    dialog = SampleBatchDialog(window, rule)
    editor = dialog.parameter_editor
    for factor in editor.factors.values():
        factor.variable.setChecked(False)
    _set_axis(dialog, "Normal_dens", "20; 30; 40")
    _set_axis(dialog, "Normal_cell", "1; 2; 3")
    dialog.variables_apply_button.click()
    assert dialog.plan is not None and dialog.plan.count == 9, dialog.status.text()
    assert dialog.matrix_count.text().startswith("9 ")
    assert dialog.status.isHidden()
    assert dialog.start_button.isEnabled()
    pairs = {(dialog.plan.values(row)["Normal_dens"], dialog.plan.values(row)["Normal_cell"])
             for row in range(dialog.plan.count)}
    assert pairs == {(density, cell) for density in (20, 30, 40) for cell in (1, 2, 3)}
    assert dialog.matrix_model.rowCount() == 9
    _set_axis(dialog, "Normal_dens", "20; 30")
    assert dialog.matrix_count.text() == ""
    assert dialog.build_matrix() and dialog.plan.count == 6
    _set_axis(dialog, "Normal_dens", "20; 30; 40")
    assert dialog.build_matrix() and dialog.plan.count == 9
    dialog.reject()
    reopened = SampleBatchDialog(window, rule)
    assert reopened.parameter_editor.values("Normal_dens") == (20.0, 30.0, 40.0)
    reopened.reject()


def test_legacy_variable_lists_restore_as_list_entries(window):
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
    assert editor.values("Normal_dens") == (20, 30, 40, 50)
    assert editor.values("Normal_cell") == (2,)
    density = editor.factors["Normal_dens"]
    assert density.mode.currentData() == "list"
    assert density.raw_values() == ["20.0", "30.0", "40.0", "50.0"]
    density.variable.setChecked(False)
    assert density.editor.isEnabled()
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
    dialog.auto_mesh.setChecked(False)
    dialog.mesh.setText("0.4")
    dialog.format.setCurrentText("STL")
    _set_axis(dialog, "Normal_cell", "1; 1.5")
    _set_axis(dialog, "Normal_dens", "20; 30")
    assert dialog.build_matrix(), dialog.status.text()
    assert dialog.plan.count == 4
    dialog.resize(760, 650)
    dialog.show()
    QTest.qWait(10)
    dialog.parameter_editor.variables.setColumnWidth(0, 230)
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
    assert reopened.parameter_editor.variables.columnWidth(0) == 230
    assert float(reopened.mesh.text()) == 0.4
    assert reopened.directory.text() == str(tmp_path / "samples")
    assert reopened.build_matrix(), reopened.status.text()
    assert reopened.plan.count == 4
    reopened.reject()
    window.chunked_generation.button.setChecked(False)


def test_morph_doe_lists_inactive_settings_and_only_shows_selected_axes(window, tmp_path, monkeypatch):
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    inputs = window.inputs
    inputs["morph_variant"].setCurrentIndex(0)
    inputs["morph_blend_mode"].setCurrentIndex(0)
    inputs[f"{MORPH_MODE}_mesh"].setText("0.25")
    assert not inputs["morph_amplitude"].isEnabled()
    assert window.input_meta["morph_blend_ratio"]["row"].isHidden()

    dialog = SampleBatchDialog(window, {"fields": [{"key": "morph_material_1"}]})
    try:
        dialog.format.setCurrentText("STL")
        assert dialog.mesh_label.text() == "STL resolution (mm)"
        assert float(dialog.mesh.text()) == 0.25
        assert dialog.auto_mesh.isChecked() and dialog.mesh.isHidden()
        dialog.auto_mesh.click()
        assert not dialog.mesh.isHidden()
        editor = dialog.parameter_editor
        assert {"morph_amplitude", "morph_blend_ratio", "morph_start", "morph_end",
                "morph_density", "morph_thickness", "morph_phase_enabled"} <= editor.factors.keys()
        assert not any(key.startswith("form.") or key.endswith("_mesh_auto") for key in editor.factors)
        assert editor.sections["Morphing"].isChecked()
        assert all(editor.variables.isRowHidden(row) for row in range(editor.variables.rowCount()))
        assert dialog.build_matrix(), dialog.status.text()
        assert dialog.matrix_model.keys == []
        assert dialog.plan.filenames == ["Gyroid.stl"]

        editor.factors["morph_variant"].set_fixed_text("Persistent phase")
        editor.factors["morph_blend_mode"].set_fixed_text("Fixed blend")
        editor.factors["morph_blend_ratio"].set_fixed_text("40")
        _set_axis(dialog, "morph_amplitude", "0.5; 1")
        dialog.mesh.setText("0.35")
        assert dialog.build_matrix(), dialog.status.text()
        assert dialog.matrix_model.keys == ["morph_amplitude"]
        assert sum(not editor.variables.isRowHidden(row) for row in range(editor.variables.rowCount())) == 1
        assert dialog.plan.count == 2
        for index, amplitude in enumerate((0.5, 1.0)):
            request, _ = dialog._sample_inputs(index)
            assert request.values["morph_amplitude"] == amplitude
            assert request.values["morph_fixed_blend"]
            assert request.values["morph_blend_ratio"] == 40
            assert request.values["mesh"] == 0.35
        assert not inputs["morph_amplitude"].isEnabled()
        assert inputs["morph_blend_mode"].currentIndex() == 0
        assert float(inputs[f"{MORPH_MODE}_mesh"].text()) == 0.25
        editor.factors["morph_amplitude"].variable.setChecked(False)
        assert dialog.build_matrix() and dialog.plan.count == 1 and dialog.matrix_model.keys == []
    finally:
        dialog.reject()

    reopened = SampleBatchDialog(window, {})
    try:
        assert float(reopened.mesh.text()) == 0.35
        assert not reopened.auto_mesh.isChecked()
        assert not reopened.parameter_editor.factors["morph_amplitude"].variable.isChecked()
    finally:
        reopened.reject()


def test_morph_doe_auto_mesh_uses_each_samples_cell_size(window, tmp_path, monkeypatch):
    from services.mesh_auto_spacing import auto_mesh_resolution
    from services.sample_naming import save_rule
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog
    from ui_components.sample_batch_inputs import MORPH_MESH_KEY
    from ui_components.sample_naming import naming_context

    settings = tmp_path / SampleBatchDialog.settings_filename
    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda _: settings)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    context = naming_context(window)
    save_rule(context, {"mesh": 0.45}, settings)
    dialog = SampleBatchDialog(window, {"fields": [{"key": MORPH_MESH_KEY}]})
    try:
        dialog.format.setCurrentText("STL")
        assert dialog.auto_mesh.isChecked() and dialog.mesh_quality.isEnabled()
        assert not dialog.mesh_quality.isWindow()
        assert float(dialog.mesh.text()) == 0.45
        dialog.auto_mesh.click()
        assert not dialog.mesh.isHidden() and not dialog.mesh_quality.isEnabled()
        dialog.auto_mesh.click()
        assert [dialog.mesh_quality.itemText(i) for i in range(dialog.mesh_quality.count())] == [
            "Fine", "Moderate", "Coarse",
        ]
        main_quality = window._auto_mesh_quality()
        dialog.mesh_quality.setCurrentText("Fine")
        for axis in ("lx", "ly", "lz"):
            dialog.parameter_editor.factors[f"{MORPH_MODE}_{axis}"].set_fixed_text("10")
        _set_axis(dialog, f"{MORPH_MODE}_cell", "0.6; 1.2")
        assert dialog.build_matrix(), dialog.status.text()
        spacings = []
        for index, cell in enumerate((0.6, 1.2)):
            expected = auto_mesh_resolution({"cell": cell}, (10, 10, 10), "fine").spacing_mm
            request, _ = dialog._sample_inputs(index)
            assert dialog.plan.values(index)[MORPH_MESH_KEY] == expected
            assert request.values["mesh"] == expected
            assert dialog.plan.filenames[index] == f"{expected:.12g}.stl"
            spacings.append(expected)
        assert spacings[0] < spacings[1]
        dialog.mesh_quality.setCurrentText("Coarse")
        assert dialog.plan is None
        assert dialog.build_matrix(), dialog.status.text()
        assert dialog.plan.values(0)[MORPH_MESH_KEY] > spacings[0]
        assert window._auto_mesh_quality() == main_quality
        dialog.format.setCurrentText("STEP")
        assert dialog.auto_mesh.isHidden() and dialog.mesh_quality.isHidden() and not dialog.mesh.isHidden()
        dialog.format.setCurrentText("STL")
        assert dialog.auto_mesh.isChecked() and dialog.mesh.isHidden()
    finally:
        dialog.reject()

    reopened = SampleBatchDialog(window, {})
    try:
        assert reopened.auto_mesh.isChecked()
        assert reopened.mesh_quality.currentText() == "Coarse"
        reopened.auto_mesh.click()
        assert float(reopened.mesh.text()) == 0.45
    finally:
        reopened.reject()


@pytest.mark.parametrize(("main_tab", "mode", "cell_key"), [
    ("lattice", "Normal", "Normal_cell"),
    ("tpms", "Gradient", "g_cell"),
    ("porous", "Stochastic Foam", "Stochastic Foam_cell"),
])
def test_doe_auto_mesh_resolves_each_mode_and_mesh_format(window, tmp_path, monkeypatch, main_tab, mode, cell_key):
    from constants import MESH_UNIT_COMBO_COMPACT_PROPERTY
    from services.mesh_auto_spacing import auto_mesh_resolution
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab(main_tab)
    window.switch_sub_tab(mode)
    mesh_key = f"{mode}_mesh"
    dialog = SampleBatchDialog(window, {"fields": [{"key": mesh_key}]})
    try:
        dialog.format.setCurrentText("OBJ")
        assert dialog.auto_mesh.isChecked() and not dialog.mesh_quality.isHidden()
        assert not any(widget.property(MESH_UNIT_COMBO_COMPACT_PROPERTY) for _, _, _, widget in dialog.fields)
        assert [dialog.mesh_quality.itemText(i) for i in range(dialog.mesh_quality.count())] == [
            "Fine", "Moderate", "Coarse",
        ]
        _set_axis(dialog, cell_key, "1; 2")
        spacing = {}
        for quality in ("Fine", "Coarse"):
            dialog.mesh_quality.setCurrentText(quality)
            assert dialog.build_matrix(), dialog.status.text()
            spacing[quality] = []
            for row in range(2):
                request, project = dialog._sample_inputs(row)
                assert project is None
                expected = auto_mesh_resolution(request.values, quality=quality.lower()).spacing_mm
                assert dialog.plan.values(row)[mesh_key] == request.values["mesh"] == expected
                assert dialog.plan.filenames[row] == f"{expected:.12g}.obj"
                spacing[quality].append(expected)
        assert spacing["Fine"][0] < spacing["Fine"][1]
        assert spacing["Fine"][0] < spacing["Coarse"][0]
        dialog.format.setCurrentText("STEP")
        assert dialog.mesh_quality.isHidden() and not dialog.mesh.isHidden()
        dialog.auto_mesh.setChecked(False)
    finally:
        dialog.reject()
    reopened = SampleBatchDialog(window, {})
    try:
        assert not reopened.auto_mesh.isChecked()
        assert reopened.mesh_quality.currentText() == "Coarse"
    finally:
        reopened.reject()


def test_multiple_doe_auto_mesh_uses_part_quality_without_changing_samples(window, tmp_path, monkeypatch):
    from copy import deepcopy
    from services.mesh_auto_spacing_constants import AUTO_MESH_ACTIVE_KEY, AUTO_MESH_QUALITY_KEY
    from services.multiple_design_model import multiple_auto_mesh_spacing
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("multiple")
    window.switch_sub_tab("Multiple")
    saved = deepcopy(window.multiple_samples)
    original_cell = window.inputs["Multiple_cell"].text()
    dialog = SampleBatchDialog(window, {})
    try:
        dialog.format.setCurrentText("STL")
        dialog.mesh_quality.setCurrentText("Fine")
        _set_axis(dialog, "Multiple_cell", "1; 2")
        assert dialog.build_matrix(), dialog.status.text()
        request, _ = dialog._sample_inputs(0)
        assert request.values[AUTO_MESH_ACTIVE_KEY]
        assert request.values[AUTO_MESH_QUALITY_KEY] == "fine"
        assert request.values["mesh"] == multiple_auto_mesh_spacing(request.values, "fine")
        assert window.multiple_samples == saved
        assert window.inputs["Multiple_cell"].text() == original_cell
    finally:
        dialog.reject()


def test_region_doe_auto_mesh_uses_region_bounds_and_cell_size(window, tmp_path, monkeypatch):
    from services.mesh_auto_spacing import auto_mesh_resolution
    from services.region_geometry_spec import axis_box_geometry
    from services.region_project_domain import RegionProject, RegionRecipe
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("regions")
    window.switch_sub_tab("Region Studio")
    geometry = axis_box_geometry((0, 0, 0), (3, 4, 5))
    region = RegionRecipe("Test region", "", cell=1.5, geometry=geometry)
    monkeypatch.setattr(window, "region_studio_project", RegionProject(regions=[region]))
    monkeypatch.setattr(window.page_builder, "_region_studio_sync_project", lambda: None)
    dialog = SampleBatchDialog(window, {})
    try:
        dialog.format.setCurrentText("STL")
        dialog.mesh_quality.setCurrentText("Fine")
        assert dialog.build_matrix(), dialog.status.text()
        _, project = dialog._sample_inputs(0)
        expected = auto_mesh_resolution({"cell": 1.5}, (3, 4, 5), "fine").spacing_mm
        assert project.regions[0].mesh == expected
        assert region.mesh != project.regions[0].mesh
    finally:
        dialog.reject()


@pytest.mark.parametrize("mode", ["Normal", "Shift", "Wall Layers", "Custom Field", "Gyroid-Diamond Morphing"])
def test_doe_density_and_thickness_have_one_input_per_sample(window, tmp_path, monkeypatch, mode):
    from PySide6.QtWidgets import QLineEdit
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_density import density_pair_keys
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(mode)
    dialog = SampleBatchDialog(window, {})
    try:
        density, thickness = density_pair_keys(mode)
        editor = dialog.parameter_editor
        factors = editor.factors
        if mode == "Custom Field":
            factors["Custom Field_custom_eq"].set_fixed_text("sin(X) + cos(Y) + sin(Z)")
        dialog.show()
        field = factors[density].editor
        assert isinstance(field, QLineEdit)
        field.setText("25")
        assert factors[density].fixed_text == "25"
        _set_axis(dialog, density, "25; 45")
        assert dialog.build_matrix(), dialog.status.text()
        calculated = [dialog.plan.values(index)[thickness] for index in range(2)]
        assert 0 < calculated[0] < calculated[1]
        _set_axis(dialog, thickness, f"{calculated[0]}; {calculated[1]}")
        assert not factors[density].variable.isChecked()
        assert dialog.build_matrix(), dialog.status.text()
        assert dialog.plan.count == 2
        assert dialog.plan.values(0)[density] < dialog.plan.values(1)[density]
        request, _ = dialog._sample_inputs(0)
        if mode == MORPH_MODE:
            assert request.values["morph_match_density"] is False
        else:
            assert request.values["thickness_control_mode"] == "thickness"
    finally:
        dialog.reject()


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize(("axis", "rounding"), [("Z", 0.), ("X", .2), ("Y", 0.)])
def test_doe_morph_end_plates_export_as_one_connected_mesh(window, tmp_path, monkeypatch, chunked, axis, rounding):
    import numpy as np
    import trimesh
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    original_chunked = window.chunked_generation.button.isChecked()
    window.chunked_generation.button.setChecked(chunked)
    dialog = SampleBatchDialog(window, {})
    try:
        dialog.format.setCurrentText("STL")
        dialog.auto_mesh.setChecked(False)
        dialog.mesh.setText("0.2")
        dialog.directory.setText(str(tmp_path / "samples_x"))
        factors = dialog.parameter_editor.factors
        for key, value in {"lx": "4", "ly": "4", "lz": "4", "cell": "2"}.items():
            factors[f"{MORPH_MODE}_{key}"].set_fixed_text(value)
        for key, value in {"material_2": "Gyroid", "thickness": "0.25"}.items():
            factors[f"morph_{key}"].set_fixed_text(value)
        spans = [4.4, 3.6, 4.2] if axis != "Z" else [4., 4., 4.]
        for key, value in {"en": "True", "axis": axis, "thk": "0.4", "rounding": str(rounding),
                           **{f"size_{name}": str(span) for name, span in zip("xyz", spans)}}.items():
            factor = factors[f"{MORPH_MODE}_sandwich_{key}"]
            factor.set_fixed_text(value)
            assert dialog.parameter_editor.sections["Sample and Boundary"].isAncestorOf(factor.variable)
        assert "Plates" not in dialog.parameter_editor.sections
        assert dialog.build_matrix(), dialog.status.text()
        request, _ = dialog._sample_inputs(0)
        assert request.values["height"] == 4.
        assert request.values["sandwich_axis"] == axis.lower()
        assert request.values["sandwich_rounding_mm"] == rounding
        dialog.start_batch()
        _wait_batch(dialog)
        assert dialog._saved == 1, dialog.status.text()
        mesh = trimesh.load_mesh(dialog.output_directory / dialog.plan.filenames[0])
        assert mesh.is_watertight and mesh.body_count == 1
        normal = "XYZ".index(axis)
        expected = np.maximum(4., spans)
        expected[normal] = 4.8
        assert np.allclose(mesh.bounds[0], 0.)
        assert mesh.bounds[1] == pytest.approx(expected)
        cap_area = np.prod([span for index, span in enumerate(spans) if index != normal])
        for coordinate in (0., expected[normal]):
            cap_faces = mesh.faces[np.all(np.isclose(mesh.vertices[mesh.faces, normal], coordinate), axis=1)]
            cap = trimesh.Trimesh(mesh.vertices, cap_faces, process=False)
            assert cap.area == pytest.approx(cap_area, abs=.06)
    finally:
        dialog.reject()
        window.chunked_generation.button.setChecked(original_chunked)


def test_doe_exposes_existing_sandwich_connection_controls_when_disabled(window, tmp_path, monkeypatch):
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    window.inputs["Normal_sandwich_en"].setChecked(False)
    dialog = SampleBatchDialog(window, {})
    try:
        from PySide6.QtCore import Qt

        factors = dialog.parameter_editor.factors
        copies = dialog.parameter_editor.inspector.copies
        toggle = copies[window.inputs["Normal_sandwich_en"]]
        axes = [copies[window.inputs[f"Normal_sandwich_axis_{axis}"]] for axis in "xyz"]
        axis_row = axes[0].parentWidget()
        assert all(button.parentWidget() is axis_row for button in axes)
        assert factors["Normal_sandwich_axis"].variable.parentWidget() is axis_row
        assert toggle.parentWidget() is factors["Normal_sandwich_en"].variable.parentWidget()
        assert toggle.parentWidget() is not axis_row
        thickness = factors["Normal_sandwich_thk"]
        dimensions = [factors[f"Normal_sandwich_size_{axis}"] for axis in "xyz"]
        dimension_row = dimensions[0].editor.parentWidget()
        assert all(factor.editor.parentWidget() is dimension_row for factor in dimensions)
        assert [dimension_row.layout().indexOf(factor.editor) for factor in dimensions] == [2, 5, 8]
        assert not dimension_row.isHidden()
        assert all(not factor.editor.isEnabled() and not factor.variable.isEnabled() for factor in dimensions)
        assert not axes[-1].isEnabled() and axis_row.isHidden()
        assert thickness.editor.parentWidget().isHidden()
        assert factors["Normal_sandwich_en"].variable.isHidden()
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
        assert not axis_row.isHidden() and not thickness.editor.parentWidget().isHidden()
        assert all(factor.editor.isEnabled() and factor.variable.isEnabled() for factor in dimensions)
        QTest.mouseClick(axes[-1], Qt.MouseButton.LeftButton)
        assert axes[-1].isChecked() and sum(button.isChecked() for button in axes) == 1
        assert all(factor.editor.isEnabled() for factor in dimensions)
        dimensions[0].set_fixed_text("22")
        dimensions[0].variable.setChecked(True)
        assert not dimensions[0].editor.isEnabled() and dimensions[1].editor.isEnabled()
        dimensions[0].variable.setChecked(False)
        thickness.set_fixed_text("0.4")
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
        assert axis_row.isHidden() and thickness.editor.parentWidget().isHidden()
        assert all(not factor.editor.isEnabled() for factor in dimensions)
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
        assert thickness.editor.text() == "0.4"
        assert dimensions[0].editor.text() == "22"
        factors["Normal_sandwich_rounding"].set_fixed_text("0.2")
        assert dialog.build_matrix(), dialog.status.text()
        request, _ = dialog._sample_inputs(0)
        assert request.values["sandwich_enabled"] is True
        assert request.values["sandwich_axis"] == "z"
        assert request.values["sandwich_thickness"] == 0.4
        assert request.values["sandwich_rounding_mm"] == 0.2
        assert not window.inputs["Normal_sandwich_en"].isChecked()
    finally:
        dialog.reject()


def test_morph_doe_restores_previous_plates_as_shared_sandwich_settings(window, tmp_path, monkeypatch):
    from services.sample_naming import save_rule
    from services.tpms_morph_field import MORPH_MODE
    from ui_components.sample_batch_dialog import SampleBatchDialog

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    legacy = {"morph_plate_bottom": "True", "morph_plate_top": "True",
              "morph_plate_bottom_thickness": "0.4", "morph_plate_top_thickness": "0.8"}
    save_rule(f"tpms/{MORPH_MODE}", {"axes": {key: {"fixed": value} for key, value in legacy.items()}},
              tmp_path / SampleBatchDialog.settings_filename)
    dialog = SampleBatchDialog(window, {})
    try:
        factors = dialog.parameter_editor.factors
        assert factors[f"{MORPH_MODE}_sandwich_en"].fixed_text == "True"
        assert factors[f"{MORPH_MODE}_sandwich_axis"].fixed_text == "Z"
        assert float(factors[f"{MORPH_MODE}_sandwich_thk"].fixed_text) == pytest.approx(.6)
        factors[f"{MORPH_MODE}_sandwich_thk"].set_fixed_text("0.7")
    finally:
        dialog.reject()

    reopened = SampleBatchDialog(window, {})
    try:
        assert reopened.parameter_editor.factors[f"{MORPH_MODE}_sandwich_thk"].fixed_text == "0.7"
    finally:
        reopened.reject()


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("mode", ["Normal", "Gyroid-Diamond Morphing"])
def test_doe_varies_tpms_morphology_in_one_batch(window, tmp_path, monkeypatch, chunked, mode):
    import trimesh

    from services.tpms_morphology import (
        TPMS_MORPHOLOGY_KEY, TPMS_PHASE_B, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE,
    )
    from ui_components.sample_batch_dialog import SampleBatchDialog
    from ui_components.tpms_morphology_selector import ZERO_THICKNESS_SURFACE_LABEL

    monkeypatch.setattr("ui_components.sample_batch_dialog.app_data_file", lambda name: tmp_path / name)
    window.switch_main_tab("tpms")
    window.switch_sub_tab(mode)
    original_chunked = window.chunked_generation.button.isChecked()
    original_morphology = (window.tpms_morphology, window.tpms_solid_phase)
    window.chunked_generation.button.setChecked(chunked)
    window._set_tpms_morphology(TPMS_SOLID, TPMS_PHASE_B)
    dialog = SampleBatchDialog(window, {"fields": [{"key": TPMS_MORPHOLOGY_KEY}]})
    try:
        factors = dialog.parameter_editor.factors
        for key, value in {"lx": "4", "ly": "4", "lz": "4", "cell": "2"}.items():
            factors[f"{mode}_{key}"].set_fixed_text(value)
        if mode == "Normal":
            factors["Normal_dens"].set_fixed_text("30")
            factors["Normal_type"].set_fixed_text("Gyroid")
        else:
            factors["morph_material_1"].set_fixed_text("Gyroid")
            factors["morph_material_2"].set_fixed_text("Gyroid")
        dialog.auto_mesh.setChecked(False)
        dialog.directory.setText(str(tmp_path / "morphologies_x"))
        dialog.mesh.setText("0.2")
        dialog.format.setCurrentText("STL")
        _set_axis(dialog, TPMS_MORPHOLOGY_KEY, f"Sheet; {ZERO_THICKNESS_SURFACE_LABEL}")

        assert dialog.build_matrix(), dialog.status.text()
        assert dialog.plan.count == 2
        expected = {"Sheet": TPMS_SHEET, ZERO_THICKNESS_SURFACE_LABEL: TPMS_SURFACE}
        for index in range(dialog.plan.count):
            label = dialog.plan.values(index)[TPMS_MORPHOLOGY_KEY]
            for preview in (False, True):
                request, _ = dialog._sample_inputs(index, preview=preview)
                assert request.values[TPMS_MORPHOLOGY_KEY] == expected[label]
        assert window.tpms_morphology == TPMS_SOLID
        assert window.tpms_solid_phase == TPMS_PHASE_B
        assert window.tpms_morphology_selectors["Normal"].combo.currentText() == "Network B"

        dialog.start_batch()
        _wait_batch(dialog)
        assert dialog._saved == 2, dialog.status.text()
        for index, filename in enumerate(dialog.plan.filenames):
            mesh = trimesh.load_mesh(dialog.output_directory / filename)
            assert len(mesh.faces) > 0
            is_sheet = dialog.plan.values(index)[TPMS_MORPHOLOGY_KEY] == "Sheet"
            assert bool(mesh.is_watertight) == is_sheet
    finally:
        dialog.reject()
        window._set_tpms_morphology(*original_morphology)
        window.chunked_generation.button.setChecked(original_chunked)


def test_doe_zero_thickness_surface_generates_in_all_tpms_subtabs(window, monkeypatch):
    from mode_catalog import TPMS_MODES
    from services.model_mesh_parts import iter_model_mesh_parts
    from services.model_service import generate_model
    from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_SURFACE
    from ui_components.sample_batch_inputs import batch_fields, prepare_sample
    from ui_components.tpms_morphology_selector import ZERO_THICKNESS_SURFACE_LABEL

    monkeypatch.setattr(window, "schedule_live_preview", lambda *args: None)
    source = dict(length=6., width=6., height=6., mesh=.6, boundary="Cuboid", radius=0.,
                  cell=3., density=30., tpms="Gyroid", lattice_family="tpms")
    monkeypatch.setattr(window, "architecture_regions_sources", {"tpms": source}, raising=False)
    monkeypatch.setattr(window, "architecture_regions_active", {"tpms": True}, raising=False)
    window.switch_main_tab("tpms")
    window.chunked_generation.button.setChecked(False)
    for mode in TPMS_MODES:
        window.switch_sub_tab(mode)
        if mode == "Custom Field":
            window.inputs["Custom Field_custom_eq"].setPlainText("sin(X)*cos(Y)+sin(Y)*cos(Z)+sin(Z)*cos(X)")
        fields = batch_fields(window, {})
        values = {key: value for key, _, value, _ in fields}
        assert TPMS_MORPHOLOGY_KEY in values, mode
        values.update({key: "6" for key in values if key.endswith(("_lx", "_ly", "_lz"))})
        if mode == "Gyroid-Diamond Morphing":
            values[f"{mode}_cell"] = "3"
        values[TPMS_MORPHOLOGY_KEY] = ZERO_THICKNESS_SURFACE_LABEL
        request, _ = prepare_sample(window, fields, values, .6, "STL")
        assert request.values[TPMS_MORPHOLOGY_KEY] == TPMS_SURFACE, mode
        model = generate_model(request.mode, request.values)
        assert model.stats.solid_volume == 0.0 and model.solid_signed_field is None, mode
        assert any(len(part.faces) for part in iter_model_mesh_parts(model)), mode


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
    dialog.auto_mesh.setChecked(False)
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
