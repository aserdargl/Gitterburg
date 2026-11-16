"""Naming rules, real form discovery, and generation snapshot regression checks."""

from types import SimpleNamespace

import pytest

from PySide6.QtCore import Qt

from services.sample_naming import load_rules, sample_name, save_rule, unique_name
from source_behavior_fixtures import behavior_window, clean_widgets  # noqa: F401
from ui_components.sample_naming import SampleNamingDialog, form_fields, naming_snapshot


@pytest.mark.usefixtures("clean_widgets")
def test_only_editable_active_page_parameters_are_discovered(qt_application):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QStackedWidget, QTabWidget, QVBoxLayout, QWidget
    from ui_components.collapsible_group_box import CollapsibleGroupBox

    stack = QStackedWidget()
    inactive, active = QWidget(), QWidget()
    stack.addWidget(inactive)
    stack.addWidget(active)
    QVBoxLayout(inactive).addWidget(QLineEdit("other mode"))
    layout = QVBoxLayout(active)
    fields = {"Active_live_preview": QCheckBox("Live"), "Active_cell": QLineEdit("3"),
              "Active_result": QLineEdit("read only"), "Active_disabled": QLineEdit("disabled"),
              "Active_single_choice": QComboBox()}
    fields["Active_result"].setReadOnly(True)
    fields["Active_disabled"].setEnabled(False)
    fields["Active_single_choice"].addItem("Only choice")
    for widget in fields.values():
        layout.addWidget(widget)
    group = CollapsibleGroupBox("Advanced")
    fields["Active_seed"] = QLineEdit("10")
    group.layout().addWidget(fields["Active_seed"])
    group.setChecked(False)
    layout.addWidget(group)
    tabs = QTabWidget()
    for key in ("Active_first", "Active_second"):
        page = QWidget()
        fields[key] = QLineEdit(key)
        QVBoxLayout(page).addWidget(fields[key])
        tabs.addTab(page, key)
    tabs.setCurrentIndex(1)
    layout.addWidget(tabs)
    owner = SimpleNamespace(stacked_widget=stack, current_mode="Active", inputs=fields,
                            page_index_by_mode={"Active": 1},
                            _serialize_widget_value=lambda widget: widget.text())
    # Use the active mode even if the inspector's stack still points to another page.
    assert [key for key, _, _ in form_fields(owner)] == ["Active_cell", "Active_seed", "Active_second"]


def test_dialog_automatically_uses_current_main_and_sub_tab(window):
    for main_tab, mode, expected in (("tpms", "Normal", "Normal_cell"),
                                     ("lattice", "Hybrid", "structures.0.tpms"),
                                     ("porous", "Stochastic Foam", "Stochastic Foam_lx")):
        window.switch_main_tab(main_tab)
        window.switch_sub_tab(mode)
        dialog = SampleNamingDialog(window)
        assert dialog.context == f"{main_tab}/{mode}"
        keys = {key for key, _, _ in dialog.fields}
        assert expected in keys
        assert not any(key.endswith("_live_preview") for key in keys)
        if mode != "Normal":
            assert not any(key.startswith("Normal_") for key in keys)
        dialog.open_batch()
        assert dialog.batch.context == dialog.context
        assert {key for key, _, _, _ in dialog.batch.fields} <= keys
        dialog.reject()


def test_order_decimal_labels_and_safe_names(tmp_path):
    rule = {"fields": [{"key": key, "label": key} for key in ("a", "b", "c", "d", "e")],
            "separator": "-", "decimal": "."}
    values = dict(a="Gyroid", b=4.5, c=20, d="Diamond", e=0)
    assert sample_name(rule, values) == "Gyroid-4.5-20-Diamond-0"
    rule["decimal"] = "_"
    assert sample_name(rule, values) == "Gyroid-4_5-20-Diamond-0"
    rule["labels"] = True
    assert sample_name(rule, values).startswith("a=Gyroid-b=4_5")
    values["a"] = 'bad:/\\*?name'
    assert not any(char in sample_name(rule, values) for char in ':\\/*?')
    assert unique_name("Gyroid", ["gyroid", "Gyroid-02"]) == "Gyroid-03"
    path = tmp_path / "rules.json"
    save_rule("tpms/Normal", rule, path)
    save_rule("lattice/Normal", {"fields": []}, path)
    assert load_rules(path)["tpms/Normal"] == rule
    assert sample_name(rule, {}) == ""
    from ui_components.mesh_export_dialog import _default_mesh_filename
    from services.mesh_exporter import export_mesh_path
    assert _default_mesh_filename("Gyroid-4.5", "STL") == "Gyroid-4.5.stl"
    assert export_mesh_path("Gyroid-4.5", "STL") == "Gyroid-4.5.stl"


def test_real_fields_dialog_persistence_and_snapshots(window):
    from ui_components.mesh_export_dialog import _default_mesh_filename


    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    fields = form_fields(window)
    keys = [key for key, _, _ in fields]
    assert "Normal_type" in keys and "Normal_cell" in keys and "Normal_lx" in keys
    assert keys.index("Normal_type") < keys.index("Normal_cell") < keys.index("Normal_lx")
    dialog = SampleNamingDialog(window)
    cell_row = next(row for row in range(dialog.available.rowCount())
                    if dialog.available.item(row, 0).data(Qt.ItemDataRole.UserRole) == "Normal_cell")
    dialog.available.item(cell_row, 3).setCheckState(Qt.CheckState.Checked)
    assert dialog.rule()["fields"][0]["key"] == "Normal_cell"
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem
    assert dialog.available.columnWidth(3) == dialog.available.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + 16
    delegate = dialog.available.itemDelegateForColumn(3)
    index = dialog.available.model().index(cell_row, 3)
    key_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    assert delegate.editorEvent(key_event, dialog.available.model(), QStyleOptionViewItem(), index)
    assert dialog.sequence.count() == 0
    assert delegate.editorEvent(key_event, dialog.available.model(), QStyleOptionViewItem(), index)
    assert dialog.rule()["fields"][0]["key"] == "Normal_cell"
    dialog.available.item(cell_row, 1).setText("Cell size")
    assert dialog.rule()["fields"][0]["label"] == "Cell size"
    dialog.search.setText("Normal_cell_not_found")
    assert dialog.available.isRowHidden(cell_row)
    assert len(dialog.rule()["fields"]) == 1
    dialog.search.clear()
    dialog.available.item(cell_row, 3).setCheckState(Qt.CheckState.Unchecked)
    assert dialog.sequence.count() == 0
    dialog.add_field("Normal_cell")
    dialog.add_field("Normal_type")
    assert [field["key"] for field in dialog.rule()["fields"]] == ["Normal_cell", "Normal_type"]
    dialog.sequence.move_block(0, 1)
    assert [field["key"] for field in dialog.rule()["fields"]] == ["Normal_type", "Normal_cell"]
    dialog.add_field("Normal_cell")
    assert dialog.sequence.count() == 2
    dialog.sequence.setCurrentRow(1)
    dialog.rename_block("CellSize")
    assert dialog.rule()["fields"][1]["label"] == "CellSize"
    dialog.sequence.setCurrentRow(0)
    dialog.remove_selected()
    dialog.add_field("Normal_type")
    assert [field["key"] for field in dialog.rule()["fields"]] == ["Normal_cell", "Normal_type"]
    assert dialog.preview.text()
    expected = dialog.rule()
    dialog.resize(480, 500)
    dialog.show()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    assert dialog.width() == 480
    assert dialog.available.columnCount() == 5
    from PySide6.QtWidgets import QHeaderView
    assert dialog.available.horizontalHeader().sectionResizeMode(4) == QHeaderView.ResizeMode.Stretch
    assert dialog.available.horizontalHeader().visualIndex(3) == 0
    assert not dialog.available.item(cell_row, 0).flags() & Qt.ItemFlag.ItemIsUserCheckable
    dialog.splitter.setSizes([200, 150, 75])
    QApplication.processEvents()
    splitter_sizes = dialog.splitter.sizes()
    dialog.move(20, 50)
    for column, width in enumerate((170, 190, 90)):
        dialog.available.horizontalHeader().resizeSection(column, width)
    dialog.save()
    reopened = SampleNamingDialog(window)
    assert [reopened.available.columnWidth(column) for column in range(3)] == [170, 190, 90]
    assert reopened.rule() == expected
    assert reopened.size() == dialog.size()
    reopened.show()
    QApplication.processEvents()
    assert (reopened.pos() - dialog.pos()).manhattanLength() <= 4
    assert all(abs(a - b) <= 3 for a, b in zip(reopened.splitter.sizes(), splitter_sizes))
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDropEvent

    class InternalDrop(QDropEvent):
        def source(self):
            return reopened.sequence

    reopened.sequence.setCurrentRow(0)
    target = reopened.sequence.visualItemRect(reopened.sequence.item(1)).center()
    event = InternalDrop(QPointF(target), Qt.DropAction.MoveAction, QMimeData(),
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    reopened.sequence.dropEvent(event)
    assert event.isAccepted()
    assert reopened.rule()["fields"] == list(reversed(expected["fields"]))
    assert reopened.preview.text() == sample_name(reopened.rule(), reopened.values)
    for column, width in enumerate((100, 120, 80)):
        reopened.available.setColumnWidth(column, width)
    QApplication.processEvents()
    header = reopened.available.horizontalHeader()
    assert header.sectionViewportPosition(4) + header.sectionSize(4) == reopened.available.viewport().width()
    reopened.reject()
    cancelled_reopen = SampleNamingDialog(window)
    assert [cancelled_reopen.available.columnWidth(column) for column in range(3)] == [100, 120, 80]
    assert cancelled_reopen.rule() == expected
    cancelled_reopen.reject()
    # Changing the form after generation must not rename the old sample.
    window.inputs["Normal_cell"].setText("4.5")
    snapshot = naming_snapshot(window)
    model = SimpleNamespace()
    window.current_model = model
    window._sample_naming_product = (id(model), snapshot)
    before = window._configured_sample_name()
    window.inputs["Normal_cell"].setText("9")
    assert window._configured_sample_name() == before
    filename = window._lattice_export_filename("output.stl")
    assert "4.5" in _default_mesh_filename(filename, "STL")
    window.switch_main_tab("lattice")
    assert load_rules().get("lattice/Normal") is None
    window._sample_naming_product = None
    window.current_model = None


def test_nested_material_fields_follow_form_order(window):

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Hybrid")
    fields = form_fields(window)
    keys = [key for key, _, _ in fields]
    assert any(key.startswith("structures.0.") for key in keys)
    assert len(keys) == len(set(keys))
    labels = {key: label for key, label, _ in fields}
    assert labels["structures.0.tpms"] == "Structures 1: Material"


def test_generate_refreshes_name_from_new_parameters(window, monkeypatch):
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    save_rule("tpms/Normal", {"fields": [{"key": "Normal_type"}, {"key": "Normal_cell"}],
                              "separator": "-", "decimal": "."})
    monkeypatch.setattr(window, "_render_current_model", lambda *args: None)
    monkeypatch.setattr(window, "record_last_generated_product", lambda *args: None)
    monkeypatch.setattr(window, "_complete_product_action", lambda *args: None)
    model = SimpleNamespace()
    monkeypatch.setattr(window.model_cache, "get", lambda *args: model)
    window.inputs["Normal_type"].setCurrentText("Gyroid")
    window.inputs["Normal_cell"].setText("4.5")
    first = window._prepare_generation_request("Normal", False)
    assert window._start_cached_generation_request(first)
    assert window._lattice_export_filename("output.stl") == "Gyroid-4.5.stl"
    window.inputs["Normal_cell"].setText("8")
    # Before another Generate, the existing product retains its own dimensions.
    assert window._lattice_export_filename("output.stl") == "Gyroid-4.5.stl"
    second = window._prepare_generation_request("Normal", False)
    assert window._start_cached_generation_request(second)
    assert window._lattice_export_filename("output.stl") == "Gyroid-8.stl"
    window.current_model = None
    window._sample_naming_product = None


@pytest.mark.usefixtures("clean_widgets")
def test_wrapped_blocks_stay_in_grid_after_repeated_drops(qt_application):
    from PySide6.QtCore import QMimeData, QPointF, QPersistentModelIndex
    from PySide6.QtGui import QDropEvent
    from PySide6.QtWidgets import QListWidgetItem
    from ui_components.sample_naming_blocks import NamingBlocks

    blocks = NamingBlocks()
    blocks.resize(480, 180)
    for index in range(12):
        item = QListWidgetItem(f"Parameter {index}")
        item.setData(Qt.ItemDataRole.UserRole, index)
        blocks.addItem(item)
    blocks.show()
    qt_application.processEvents()
    assert blocks.movement() == blocks.Movement.Static

    class InternalDrop(QDropEvent):
        def source(self):
            return blocks

    for source, target in ((0, 8), (8, 1), (11, 0), (2, 11), (10, 3)):
        expected = [blocks.item(row).data(Qt.ItemDataRole.UserRole) for row in range(blocks.count())]
        moved = expected.pop(source)
        expected.insert(target, moved)
        blocks.setCurrentRow(source)
        blocks._drag_index = QPersistentModelIndex(blocks.currentIndex())
        rect = blocks.visualItemRect(blocks.item(target))
        point = rect.center()
        point.setX(rect.right() - 2 if target > source else rect.left() + 2)
        event = InternalDrop(QPointF(point), Qt.DropAction.MoveAction, QMimeData(),
                             Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        blocks.dropEvent(event)
        qt_application.processEvents()
        assert [blocks.item(row).data(Qt.ItemDataRole.UserRole) for row in range(blocks.count())] == expected
        rects = [blocks.visualItemRect(blocks.item(row)) for row in range(blocks.count())]
        assert all(rect.height() <= 36 for rect in rects)
        assert all(not first.intersects(second) for row, first in enumerate(rects) for second in rects[row + 1:])
        assert blocks._drop_slot is None
    blocks.close()


def test_tabs_independent_filters_and_native_choice_lists(window):
    from PySide6.QtWidgets import QComboBox, QApplication

    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    root = SampleNamingDialog(window)
    for key in ("Normal_type", "Normal_dens", "Normal_cell"):
        root.add_field(key)
    assert root.tabs.count() == 3
    assert root.tabs.currentIndex() == 0
    root.open_batch()
    batch = root.batch
    assert not batch.isWindow()
    editor = batch.parameter_editor
    while editor.variables.rowCount():
        editor.variables.setCurrentCell(0, 0)
        editor.move_selected_to_fixed()
    editor.add_variable("Normal_type")
    editor.add_variable("Normal_dens", ["20", "30", "40"])
    editor.add_variable("Normal_cell", ["1", "2", "3"])
    root.show()
    QApplication.processEvents()
    material_row = editor.variable_row("Normal_type")
    combo = editor.variables.indexWidget(editor.variables.model().index(material_row, 2))
    from ui_components.custom_widgets import _NoScrollComboBox
    assert isinstance(combo, _NoScrollComboBox)
    assert all(isinstance(control, _NoScrollComboBox) for control in root.findChildren(QComboBox))
    source = window.inputs["Normal_type"]
    assert [combo.itemText(row) for row in range(1, combo.count())] == [source.itemText(row) for row in range(source.count())]
    alternative = next(row for row in range(1, combo.count()) if combo.itemText(row) != source.currentText())
    combo.setCurrentIndex(alternative)
    combo.activated.emit(alternative)
    assert editor.variables.item(material_row, 2).text() == combo.currentText()
    assert batch.build_matrix(), batch.status.text()
    assert batch.plan.count == 18
    batch.matrix_filter.column.setCurrentIndex(batch.matrix_filter.column.findData(batch.matrix_model.keys.index("Normal_dens")))
    batch.matrix_filter.search.setText("20")
    assert batch.matrix_proxy.rowCount() == 6
    editor.fixed_filter.search.setText("no_such_fixed_property")
    density_row = editor.variable_row("Normal_dens")
    assert not editor.variables.isRowHidden(density_row)
    editor.variable_filter.column.setCurrentIndex(editor.variable_filter.column.findData(1))
    editor.variable_filter.search.setText("20")
    assert not editor.variables.isRowHidden(density_row)
    assert editor.variables.isRowHidden(editor.variable_row("Normal_cell"))
    assert batch.matrix_proxy.rowCount() == 6
    assert batch.plan.count == 18
    # A naming edit changes the matrix rule without discarding variable values.
    root.tabs.setCurrentIndex(0)
    root.labels.setChecked(True)
    root.tabs.setCurrentIndex(1)
    assert batch.rule["labels"] is True
    assert editor.values("Normal_dens") == (20, 30, 40)
    assert batch.build_matrix()
    assert "=" in batch.plan.filenames[0]
    root.reject()

