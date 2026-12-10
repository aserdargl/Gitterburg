from __future__ import annotations

from source_behavior_fixtures import select_mode

import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from constants import MESH_AUTO_TARGET_POINTS
from modules.printing.catalog import FDM_GCODE_WORKFLOW, FDM_MODEL_WORKFLOW
from core.analysis import MeshStats
from mode_catalog import (
    MAIN_TABS,
    MODE_TITLES,
    NON_GENERATIVE_MODES,
    PLACEHOLDER_MODES,
    SUB_TABS,
)
from services.model_entities import GeneratedModel
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin


ROOT = Path(__file__).resolve().parents[1]
FDM_PAGE_PATH = ROOT / "modules" / "printing" / "pages.py"
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


def _select_fdm_workflow(window, workflow):
    tabs = window.sub_tab_bar
    tabs.setCurrentIndex(next(index for index in range(tabs.count()) if tabs.tabData(index) == workflow))


def test_fdm_workflow_tabs_switch_commands_and_controls(window, monkeypatch):
    select_mode(window, "fdm", "FDM")
    controls = window.orca_slicer_controls
    sections = window.page_meta["FDM"]["inspector_sections"]
    calls = []
    monkeypatch.setattr(window, "apply_fdm_printing_settings", lambda: calls.append("model"))
    monkeypatch.setattr(controls, "_printer", lambda: None)
    def record_slice():
        calls.append("gcode")

    controls.slice_button.clicked.connect(record_slice)
    command = window.sticky_generate_btn
    _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
    assert not window.mode_navigation_frame.isHidden()
    assert command.text() == "FDM Model"
    assert sections["printer"].isHidden()
    assert sections["plate"].isHidden()
    assert not window.sticky_output_btn.isHidden()
    command.click()
    assert calls == ["model"]
    _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    assert command.text() == "Slice"
    assert not sections["printer"].isHidden()
    assert not sections["plate"].isHidden()
    assert window.sticky_output_btn.isHidden()
    assert window.fdm_actions_group.isHidden()
    was_ready = controls.slice_button.isEnabled()
    controls.slice_button.setEnabled(True)
    window.workspace_commands.sync()
    command.click()
    assert calls == ["model", "gcode"]
    controls.slice_button.clicked.disconnect(record_slice)
    controls.slice_button.setEnabled(was_ready)
    _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
    assert command.text() == "FDM Model"
    assert not window.sticky_output_btn.isHidden()


def test_fdm_named_parameters_follow_filament_and_reload(window, monkeypatch, tmp_path):
    from PySide6.QtCore import QSettings, QSignalBlocker
    from PySide6.QtWidgets import QApplication
    from ui_components.printing_parameter_profiles import QInputDialog, QMessageBox

    select_mode(window, "fdm", "FDM")
    controls = window.orca_slicer_controls
    profiles = controls.parameter_profiles
    settings_path = tmp_path / "fdm_parameters.ini"
    monkeypatch.setattr(profiles, "settings", QSettings(str(settings_path), QSettings.Format.IniFormat))
    monkeypatch.setattr(controls, "_save_selection", lambda: None)
    monkeypatch.setattr(controls, "initial_load", False)
    controls.set_workflow(False)
    QApplication.processEvents()
    model_key = profiles.key
    _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    filament = controls.filament
    original = filament.currentIndex()
    first = filament.count()
    field = controls.parameter_inputs["layer_thickness"]
    try:
        with QSignalBlocker(filament):
            filament.addItem("Test PLA", "Test PLA")
            filament.addItem("Test PETG", "Test PETG")
        filament.setCurrentIndex(first)
        assert controls.support.currentData() == "0"
        monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Fine PLA", True))
        profiles.save_action.trigger()
        controls.support.setCurrentIndex(controls.support.findData("1"))
        field.setText("0.12")
        field.editingFinished.emit()
        controls.groups.group_gap.setValue(7.5)
        filament.setCurrentIndex(first + 1)
        assert controls.support.currentData() == "0"
        assert field.text() == controls.parameter_defaults["layer_thickness"]
        assert profiles.selector.currentText() == "Default"

        profiles.settings.sync()
        profiles.settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
        filament.setCurrentIndex(first)
        assert profiles.selector.currentText() == "Fine PLA"
        assert controls.support.currentData() == "1"
        assert field.text() == "0.12"
        assert controls.groups.group_gap.value() == 7.5
        _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
        QApplication.processEvents()
        assert profiles.key == model_key
        assert profiles.selector.currentText() == "Default"
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
        QApplication.processEvents()
        assert profiles.selector.currentText() == "Fine PLA"
        monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Detailed PLA", True))
        profiles.rename_action.trigger()
        assert profiles.selector.currentText() == "Detailed PLA"
        profiles.selector.setCurrentIndex(0)
        assert field.text() == controls.parameter_defaults["layer_thickness"]
        assert not profiles.delete_action.isEnabled()
        profiles._delete()
        assert profiles.selector.count() == 2
        profiles.selector.setCurrentIndex(1)
        assert profiles.delete_action.isEnabled()
        monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Cancel)
        profiles.delete_action.trigger()
        assert profiles.selector.currentText() == "Detailed PLA"
        monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
        profiles.delete_action.trigger()
        assert profiles.selector.currentText() == "Default"
        assert field.text() == controls.parameter_defaults["layer_thickness"]
        assert not profiles.delete_action.isEnabled()
        profiles.settings.sync()
        profiles.settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
        filament.setCurrentIndex(first + 1)
        filament.setCurrentIndex(first)
        assert profiles.selector.count() == 1
        assert profiles.selector.currentText() == "Default"
    finally:
        with QSignalBlocker(filament):
            filament.removeItem(first + 1)
            filament.removeItem(first)
            filament.setCurrentIndex(original)
        controls._selection_changed()
        _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
        QApplication.processEvents()


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_build_plate_top_and_bottom_are_orbitable(window, mode):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from services.fdm_plate import OrcaBed

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    plate = window.orca_slicer_controls.plate if mode == "FDM" else window.sla_slicer_controls.plate.view
    previous_bed = plate.bed
    orbit = plate.orbit
    plate.set_bed(OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
    window.right_preview_stack.setCurrentWidget(plate)
    try:
        assert plate.layout().itemAt(0).layout().itemAt(0).widget().text() == "Auto Arrange"
        assert plate.snap_toggle.isVisible()
        for view, z in (("Top", 1), ("Bottom", -1)):
            window._set_viewport_view(view)
            assert plate.view_orientation()[0][2] == pytest.approx(z)
            assert orbit.isVisible()
            center = orbit.rect().center()
            end = center + QPoint(0, 30 * z)
            QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=center)
            QTest.mouseMove(orbit, end)
            QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=end)
            assert abs(plate.view_orientation()[0][2]) < 0.999
        plate.reset_camera()
        assert orbit.elevation == 38
    finally:
        plate.set_bed(previous_bed)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_adds_ungrouped_specimens_as_top_level_rows(window, mode):
    from services.sla_plate import SlaBed, SlaSpecimen

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    previous = controls.printer_name, controls.bed
    try:
        controls.clear()
        controls.set_bed("Test bed", SlaBed(0, 0, 100, 80, 100))
        for name in ("First", "Second"):
            controls.add_specimen(SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False))
        first, second = (controls.tree.topLevelItem(row) for row in range(2))
        assert controls.tree.topLevelItemCount() == 2
        assert [first.text(0), second.text(0)] == ["First", "Second"]
        assert not controls.frame_toggle.isEnabled()
        assert not controls.view.parcels
        assert [placement.group for placement in controls.slice_placements] == [None, None]

        position = controls.view.positions[0]
        x, y = position.x, position.y
        controls._commit_area("group", ((x - 1, y - 1), (x + 6, y - 1), (x + 6, y + 6), (x - 1, y + 6)))
        group = controls.tree.currentItem()
        assert group.text(0) == "Group 1"
        assert group.child(0) is first
        assert controls.tree.topLevelItem(0) is second
        assert controls.frame_toggle.isEnabled()
        controls.view.select_part(controls.view.parts[0])
        controls.view.remove_selected()
        assert controls.tree.topLevelItemCount() == 1
        assert controls.tree.topLevelItem(0) is group
        assert group.child(0) is first
    finally:
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_specimen_numbers_follow_addition_and_compact_after_removal(window, mode):
    from PySide6.QtWidgets import QStyleOptionViewItem
    from services.sla_plate import SlaBed, SlaSpecimen

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    tree, view = controls.tree, controls.view
    previous = controls.printer_name, controls.bed

    def add(name):
        controls.add_specimen(SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False))
        return tree.currentItem()

    def display(item):
        option = QStyleOptionViewItem()
        tree.itemDelegate().initStyleOption(option, tree.indexFromItem(item))
        return option.text

    def drawing_numbers():
        return {drawing.specimen.name: drawing.label for drawing in view.orbit._part_drawings(view.parts)}

    try:
        controls.clear()
        controls.set_bed("Test bed", SlaBed(0, 0, 100, 80, 100))
        first = add("First")
        group = controls._new_group()
        tree.setCurrentItem(first)
        second, third = add("Second"), add("Third")
        assert [display(item) for item in (first, second, third)] == ["1. First", "2. Second", "3. Third"]

        controls._move_specimen_to_group(third, group)
        assert group.child(0) is third
        assert display(group) == "Group 1"
        assert display(third) == "3. Third"
        assert drawing_numbers() == {"First": 1, "Third": 3, "Second": 2}

        tree.setCurrentItem(second)
        controls.remove.click()
        assert display(third) == "2. Third"
        third.setText(0, "Renamed")
        assert display(third) == "2. Renamed"
        tree.setCurrentItem(first)
        fourth = add("Fourth")
        assert display(fourth) == "3. Fourth"
        assert drawing_numbers() == {"First": 1, "Renamed": 2, "Fourth": 3}
        assert [placement.specimen.name for placement in controls.slice_placements] == ["First", "Renamed", "Fourth"]
    finally:
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_specimen_context_menu_moves_item_to_group(window, mode, monkeypatch):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QApplication, QMenu
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    tree = controls.tree
    previous = controls.printer_name, controls.bed

    def open_menu(item, destination=None):
        pos = tree.visualItemRect(item).center()
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, tree.viewport().mapToGlobal(pos))
        QCoreApplication.sendEvent(tree.viewport(), event)
        menu = QApplication.activePopupWidget()
        assert isinstance(menu, QMenu)
        try:
            command = menu.actions()[0]
            if not command.isEnabled():
                return False, []
            actions = {action.text(): action for action in command.menu().actions()}
            if destination is not None:
                actions[destination].trigger()
            return True, list(actions)
        finally:
            menu.close()

    try:
        controls.clear()
        controls.set_bed("Test bed", SlaBed(0, 0, 100, 80, 100))
        for name in ("First", "Second"):
            controls.add_specimen(SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False))
        first, second = (tree.topLevelItem(index) for index in range(2))
        assert open_menu(first) == (False, [])
        stationary_position = controls.view.parts[1].pos()

        ordinary_group = controls._new_group()
        ordinary_group.setText(0, "Other")
        controls._commit_area("frame", ((50, 25), (90, 25), (90, 65), (50, 65)))
        frame_group = tree.currentItem()
        destination = frame_group.text(0)
        assert open_menu(first, destination) == (True, ["Other", destination])
        assert tree.currentItem() is first
        assert frame_group.child(0) is first
        assert second.parent() is None
        assert controls.view.parts[0].pos() == stationary_position
        placement = controls.placements[1]
        assert placement.specimen.name == "First"
        assert 50 < placement.x < 90 and 25 < placement.y < 65

        assert open_menu(first, "Other") == (True, ["Other"])
        assert ordinary_group.child(0) is first
        assert frame_group.childCount() == 0
        assert [placement.specimen.name for placement in controls.placements] == ["Second", "First"]
    finally:
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_dragging_specimen_into_group_changes_membership(window, mode, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtTest import QTest
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components import sla_plate_controls
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    tree, view = controls.tree, controls.view
    previous = controls.printer_name, controls.bed

    class RowDrop(QDropEvent):
        def source(self):
            return tree

    class RowEnter(QDragEnterEvent):
        def source(self):
            return tree

    class RowDrag:
        def __init__(self, source):
            assert source is tree

        def setMimeData(self, mime):
            self.mime = mime

        def exec(self, actions):
            position = QPointF(tree.visualItemRect(ordinary_group).center())
            enter = RowEnter(position.toPoint(), actions, self.mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QCoreApplication.sendEvent(tree.viewport(), enter)
            assert enter.isAccepted()
            event = RowDrop(position, actions, self.mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QCoreApplication.sendEvent(tree.viewport(), event)
            assert event.isAccepted()
            assert event.dropAction() == Qt.DropAction.MoveAction

        def deleteLater(self):
            pass

    monkeypatch.setattr(sla_plate_controls, "QDrag", RowDrag)
    try:
        controls.clear()
        controls.set_bed("Test bed", SlaBed(0, 0, 100, 80, 100))
        for name in ("First", "Second"):
            controls.add_specimen(SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False))
        first, second = (tree.topLevelItem(index) for index in range(2))
        ordinary_group = controls._new_group()
        controls._commit_area("frame", ((50, 25), (90, 25), (90, 65), (50, 65)))
        frame_group = tree.currentItem()
        tree.setCurrentItem(second)
        tree.startDrag(Qt.DropAction.MoveAction)
        assert ordinary_group.child(0) is second
        assert tree.topLevelItemCount() == 3

        orbit = view.orbit
        view.set_camera((0, 0, 1), (0, 1, 0))
        QTest.qWait(30)

        def drag_part_to(x, y):
            placement = view.positions[0]
            points, _ = orbit.current_frame().project([(placement.x + 2.5, placement.y + 2.5, 0),
                                                        (x + 2.5, y + 2.5, 0)])
            start, end = (QPointF(*point).toPoint() for point in points)
            QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(orbit, end)
            QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=end)

        drag_part_to(48, 42)
        assert first.parent() is None
        drag_part_to(62, 42)
        assert frame_group.child(0) is first
        assert tree.topLevelItemCount() == 2
        assert tree.currentItem() is first
        assert view.group_for_part(view.parts[1]) == tree.indexOfTopLevelItem(frame_group)
        assert (view.positions[1].x, view.positions[1].y) == pytest.approx((62, 42), abs=0.5)
    finally:
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_snap_drag_and_nudge(window, mode, tmp_path):
    from PySide6.QtCore import QPointF, QSettings, Qt
    from PySide6.QtTest import QTest
    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaSpecimen

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    previous_settings = view._resolution_settings
    previous_bed = view.bed
    settings = QSettings(str(tmp_path / "plate.ini"), QSettings.Format.IniFormat)
    try:
        groups.set_bed("Test", OrcaBed(((-11, -7), (101, -7), (101, 83), (-11, 83)), (), 100))
        groups.add_specimen(SlaSpecimen("Block", (0, 0, 0), (8, 8, 8), None, False))
        window.right_preview_stack.setCurrentWidget(view)
        window._set_viewport_view("Top")
        view.bind_resolution_preference(settings)
        orbit = view.orbit
        bounds = orbit._bounds()
        default_grid = orbit.web_bed_geometry(bounds)
        view.snap_toggle.click()
        enabled_grid = orbit.web_bed_geometry(bounds)
        assert enabled_grid["revision"] > default_grid["revision"]
        view.snap_step.setValue(2.5)
        assert settings.value("placement_snap_mm", type=float) == 2.5
        assert settings.value("placement_snap_enabled", type=bool)
        snapped_grid = orbit.web_bed_geometry(bounds)
        assert snapped_grid["revision"] > enabled_grid["revision"]
        points = snapped_grid["grid"]
        segments = tuple(zip(points[::2], points[1::2]))
        grid_x = {x0 for (x0, _), (x1, _) in segments if x0 == x1}
        grid_y = {y0 for (_, y0), (_, y1) in segments if y0 == y1}
        assert grid_x == {index * 2.5 for index in range(-4, 41)}
        assert grid_y == {index * 2.5 for index in range(-2, 34)}
        QTest.qWait(30)
        part = view.parts[0]
        part.setPos(10.3, -11.2)
        part.setSelected(True)
        frame = orbit.current_frame()
        start, end = frame.project(((14.3, 15.2, 0), (28.3, 22.2, 0)))[0]
        start = QPointF(*start).toPoint()
        end = QPointF(*end).toPoint()
        QTest.mousePress(orbit, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos=start)
        QTest.mouseMove(orbit, end)
        QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos=end)
        assert part.x() > 20 and part.y() < -15
        assert part.x() in grid_x and -part.y() in grid_y
        position = part.pos()
        QTest.keyClick(orbit, Qt.Key.Key_Up)
        assert part.pos() == position + QPointF(0, -2.5)
        view.snap_toggle.click()
        assert orbit.web_bed_geometry(bounds)["grid"] == default_grid["grid"]
        QTest.keyClick(orbit, Qt.Key.Key_Right)
        assert part.pos() == position + QPointF(1, -2.5)
        assert view.grab().save(str(tmp_path / f"{mode}_snap.png"))
    finally:
        view.bind_resolution_preference(previous_settings)
        view.reset_camera()
        groups.clear()
        groups.set_bed("", previous_bed)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
def test_plate_alignment_guides_track_drag_and_remember_visibility(window, mode, size, tmp_path, monkeypatch):
    import pyvista
    from PySide6.QtCore import QPointF, QSettings, Qt
    from PySide6.QtTest import QTest

    from services.fdm_plate import OrcaBed
    from services.sla_plate import capture_specimen

    previous_size = window.size()
    window.resize(*size)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        monkeypatch.setattr(window.orca_slicer_controls, "initial_load", False)
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view, orbit = groups.view, groups.view.orbit
    previous = groups.printer_name, groups.bed, view._resolution_settings
    settings = QSettings(str(tmp_path / "guides.ini"), QSettings.Format.IniFormat)
    left = Qt.MouseButton.LeftButton
    none, ctrl = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier

    def project(x, y):
        points, _ = orbit.current_frame().project([(x, y, 0)])
        return QPointF(*points[0]).toPoint()

    def drag(start, end, modifiers=none):
        QTest.mousePress(orbit, left, modifiers, pos=project(*start))
        end = project(*end)
        QTest.mouseMove(orbit, end)
        return end

    def reset_positions():
        for part, (x, y) in zip(view.parts, ((10, 10), (20, 10), (50, 30), (80, 80))):
            part.setPos(x, -y)
        view._refresh()

    try:
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        cube = pyvista.Cube(x_length=5, y_length=5, z_length=5)
        for names in (("A", "B"), ("Reference",), ("Distant",)):
            groups._append(groups._new_group(), [capture_specimen(name, None, cube) for name in names])
        view.bind_resolution_preference(settings)
        assert view.alignment_toggle.isChecked()
        view.snap_toggle.setChecked(True)
        window.right_preview_stack.setCurrentWidget(view)
        view.set_camera((0, 0, 1), (0, 1, 0))
        QTest.qWait(70)
        assert view.rect().contains(view.alignment_toggle.geometry())
        assert view.alignment_toggle.geometry().right() < view.remove_button.geometry().left()
        reset_positions()

        end = drag((12, 12), (43, 32))
        [(start, stop)] = orbit._alignment_lines
        assert start[1] == stop[1] == -32.5
        assert (view.positions[0].x, view.positions[0].y) == (41, 30)
        assert window.grab().save(str(tmp_path / f"{mode}_alignment_guides.png"))
        QTest.mouseRelease(orbit, left, pos=end)
        assert not orbit._alignment_lines

        reset_positions()
        end = drag((12, 12), (43, 82))
        assert not orbit._alignment_lines
        QTest.mouseRelease(orbit, left, pos=end)

        reset_positions()
        end = drag((12, 12), (37, 32), ctrl)
        vertical, horizontal = orbit._alignment_lines
        assert vertical[0][0] == vertical[1][0] == 50
        assert horizontal[0][1] == horizontal[1][1] == -32.5
        assert [(p.x, p.y) for p in view.positions[:2]] == [(35, 30), (45, 30)]
        view.alignment_toggle.setChecked(False)
        assert not orbit._alignment_lines
        assert not settings.value("placement_alignment_guides", True, bool)
        QTest.mouseRelease(orbit, left, ctrl, pos=end)
        view.bind_resolution_preference(settings)
        assert not view.alignment_toggle.isChecked()

        reset_positions()
        end = drag((12, 12), (43, 32))
        assert not orbit._alignment_lines
        assert (view.positions[0].x, view.positions[0].y) == (41, 30)
        QTest.mouseRelease(orbit, left, pos=end)

        view.alignment_toggle.setChecked(True)
        reset_positions()
        groups._commit_area("group", ((7, 7), (28, 7), (28, 18), (7, 18)))
        end = drag((7, 12), (29, 32))
        assert orbit._area_preview[0] == (29, 27)
        vertical, horizontal = orbit._alignment_lines
        assert vertical[0][0] == vertical[1][0] == 50
        assert horizontal[0][1] == horizontal[1][1] == -32.5
        QTest.mouseRelease(orbit, left, pos=end)
        assert not orbit._alignment_lines
    finally:
        window.resize(previous_size)
        view.bind_resolution_preference(previous[2])
        groups.clear()
        groups.set_bed(*previous[:2])
        view.reset_camera()
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_draw_plate_area_groups_parts_and_stages_a_snapped_polygon_frame(window, mode, tmp_path, monkeypatch):
    from zipfile import ZipFile

    import pyvista
    from PySide6.QtCore import QPointF, QSettings, Qt
    from PySide6.QtTest import QTest

    from services.fdm_plate import OrcaBed, stage_fdm_plate
    from services.sla_plate import capture_specimen, stage_sla_plate

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        monkeypatch.setattr(window.orca_slicer_controls, "_load_configured_executable", lambda: None)
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    orbit = view.orbit
    previous = groups.printer_name, groups.bed, view._resolution_settings
    settings = QSettings(str(tmp_path / "drawing.ini"), QSettings.Format.IniFormat)

    def click(x, y):
        screen, _ = orbit.current_frame().project([(x, y, 0)])
        pointer = QPointF(*screen[0]).toPoint()
        QTest.mouseMove(orbit, pointer)
        QTest.mouseClick(orbit, Qt.MouseButton.LeftButton, pos=pointer)

    try:
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)),
                                       (((80, 80), (90, 80), (90, 90), (80, 90)),), 100))
        group = groups._new_group()
        cube = pyvista.Cube(x_length=5, y_length=5, z_length=5)
        for name in ("Inside", "Partial", "Outside"):
            groups._append(group, [capture_specimen(name, None, cube)])
        for part, (x, y) in zip(view.parts, ((14, 14), (38, 14), (75, 50))):
            part.setPos(x, -y)
        view._refresh()
        view.bind_resolution_preference(settings)
        view.snap_toggle.setChecked(True)
        view.snap_step.setValue(2.5)
        group_pen, frame_pen = groups.draw_group_button, groups.draw_frame_button
        for pen in (group_pen, frame_pen):
            assert pen.isEnabled() and pen.isCheckable()
            assert not pen.text() and not pen.icon().isNull()
            assert pen.menu() is None
            assert pen.width() < groups.frame_toggle.width()
        assert group_pen.icon().cacheKey() != frame_pen.icon().cacheKey()
        QTest.qWait(30)
        view.set_camera((0, 0, 1), (0, 1, 0))
        group_pen.click()
        assert group_pen.isChecked()
        QTest.qWait(20)
        assert orbit.elevation == 90
        for x, y in ((10.3, 10.4), (40.2, 10.4)):
            click(x, y)
        screen, _ = orbit.current_frame().project([(40.2, 30.4, 0)])
        QTest.mouseMove(orbit, QPointF(*screen[0]).toPoint())
        assert orbit.area_pointer == (40, 30)
        assert orbit.area_vertices == [(10, 10), (40, 10)]
        for x, y in ((40.2, 30.4), (10.3, 30.4)):
            click(x, y)
        assert orbit.area_vertices == [(10, 10), (40, 10), (40, 30), (10, 30)]
        click(10.3, 10.4)
        assert not group_pen.isChecked()

        drawn_group = groups.tree.currentItem()
        assert [drawn_group.child(i).text(0) for i in range(drawn_group.childCount())] == ["Inside"]
        assert group.childCount() == 2
        assert not view.frames
        assert {(p.specimen.name, p.x, p.y) for p in view.positions} == {
            ("Inside", 14, 14), ("Partial", 38, 14), ("Outside", 75, 50),
        }

        frame_pen.click()
        assert frame_pen.isChecked()
        for x, y in ((52.7, 10.2), (70.2, 10.2), (70.2, 20.2),
                     (60.2, 20.2), (60.2, 32.7), (52.7, 32.7)):
            click(x, y)
        assert orbit._area_overlay.grab().save(str(tmp_path / f"{mode}_drawing.png"))
        assert window.grab().save(str(tmp_path / f"{mode}_drawing_window.png"))
        QTest.keyClick(orbit, Qt.Key.Key_Return)
        frame = groups.slice_placements[-1]
        assert (frame.x, frame.y) == (52.5, 10)
        assert frame.specimen.size == (17.5, 22.5, 0.6)
        assert groups.frame_fields["width"].isEnabled()
        assert groups.frame_fields["wall"].isEnabled()
        groups.frame_fields["height"].setValue(1.2)
        frame = groups.slice_placements[-1]
        files = stage_sla_plate(tmp_path, (frame,), None)
        mesh = pyvista.read(tmp_path / files[0])
        assert mesh.n_open_edges == 0
        assert tuple(mesh.bounds) == pytest.approx((52.5, 70, 10, 32.5, 0, 1.2))
        assert mesh.volume == pytest.approx((2 * (17.5 + 22.5) * 0.8 - 4 * 0.8**2) * 1.2, rel=1e-5)
        if mode == "FDM":
            destination = tmp_path / "plate.3mf"
            assert stage_fdm_plate(destination, (frame,)) == mesh.n_cells
            with ZipFile(destination) as package:
                assert b'transform="1 0 0 0 1 0 0 0 1 52.5 10 0"' in package.read("3D/3dmodel.model")

        fields = groups.frame_fields
        assert (fields["x"].value(), fields["y"].value()) == (52.5, 10)
        fields["x"].setFocus()
        fields["x"].selectAll()
        QTest.keyClicks(fields["x"], "55")
        QTest.keyClick(fields["x"], Qt.Key.Key_Return)
        fields["y"].setValue(12)
        fields["width"].setValue(21)
        fields["depth"].setValue(27)
        frame = groups.slice_placements[-1]
        assert (frame.x, frame.y, *frame.specimen.size) == pytest.approx((55, 12, 21, 27, 1.2))
        edited_mesh = pyvista.read(tmp_path / stage_sla_plate(tmp_path, (frame,), None)[0])
        assert edited_mesh.volume == pytest.approx((2 * (21 + 27) * 0.8 - 4 * 0.8**2) * 1.2, rel=1e-5)
        fields["x"].setValue(95)
        assert fields["x"].value() == 55
        assert "inside the printable area" in window.status.text()

        groups.tree.setCurrentItem(drawn_group)
        assert fields["x"].isVisible() and fields["width"].isVisible()
        assert not fields["wall"].isVisible()
        fields["x"].setValue(15)
        fields["y"].setValue(16)
        fields["width"].setValue(22)
        assert {(p.specimen.name, p.x, p.y) for p in view.positions} == {
            ("Inside", 19, 20), ("Partial", 38, 14), ("Outside", 75, 50),
        }
        assert fields["width"].value() == 22
        previous_size = window.size()
        try:
            window.resize(window.minimumSize())
            QTest.qWait(250)
            assert window.grab().save(str(tmp_path / f"{mode}_area_editor.png"))
        finally:
            window.resize(previous_size)

        groups.tree.setCurrentItem(None)
        assert orbit.selected_area == -1
        screen, _ = orbit.current_frame().project([(32, 26, 0), (37, 31, 0)])
        start, end = (QPointF(*point).toPoint() for point in screen)
        QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(orbit, end)
        assert groups.tree.currentItem() is drawn_group
        assert orbit._area_preview
        QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=end)
        assert (fields["x"].value(), fields["y"].value()) == (20, 20)
        assert next(p for p in view.positions if p.specimen.name == "Inside").x == 24

        frame_pen.click()
        for x, y in ((75, 75), (95, 75), (95, 95), (75, 95)):
            click(x, y)
        QTest.keyClick(orbit, Qt.Key.Key_Return)
        assert "inside the printable area" in window.status.text()
        assert len(view.frames) == 1
        QTest.keyClick(orbit, Qt.Key.Key_Escape)
        assert not orbit.area_vertices
        assert not frame_pen.isChecked()
    finally:
        view.bind_resolution_preference(previous[2])
        groups.clear()
        groups.set_bed(*previous[:2])
        view.reset_camera()
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_rectangle_and_group_drag(window, mode, monkeypatch, tmp_path):
    from PySide6.QtCore import QPointF, QSettings, Qt
    from PySide6.QtTest import QTest

    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaSpecimen

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        monkeypatch.setattr(window.orca_slicer_controls, "_load_configured_executable", lambda: None)
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    orbit = view.orbit
    previous = groups.printer_name, groups.bed, view._resolution_settings
    left = Qt.MouseButton.LeftButton
    ctrl = Qt.KeyboardModifier.ControlModifier

    def project(x, y):
        screen, _ = orbit.current_frame().project([(x, y, 0)])
        return QPointF(*screen[0]).toPoint()

    def drag(start, end, modifiers=Qt.KeyboardModifier.NoModifier):
        start, end = project(*start), project(*end)
        QTest.mousePress(orbit, left, modifiers, pos=start)
        QTest.mouseMove(orbit, end)
        return end

    def positions():
        return {part.specimen.name: (part.x, part.y) for part in view.positions}

    try:
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        group = groups._new_group()
        for name in ("A", "B", "C"):
            groups._append(group, [SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False)])
        for part, (x, y) in zip(view.parts, ((14, 14), (26, 18), (75, 50))):
            part.setPos(x, -y)
        view._refresh()
        view.bind_resolution_preference(QSettings(str(tmp_path / "group.ini"), QSettings.Format.IniFormat))
        view.snap_toggle.setChecked(True)
        QTest.qWait(30)
        view.set_camera((0, 0, 1), (0, 1, 0))

        group_pen, frame_pen = groups.draw_group_button, groups.draw_frame_button
        QTest.mouseClick(group_pen, left)
        assert orbit.area_mode == "group" and group_pen.isChecked()
        QTest.mouseClick(group_pen, left)
        assert not orbit.area_mode and not group_pen.isChecked()
        QTest.mouseClick(group_pen, left)
        QTest.mouseClick(frame_pen, left)
        assert frame_pen.isChecked() and not group_pen.isChecked()
        assert orbit.area_mode == "frame"
        assert orbit.cursor().shape() == Qt.CursorShape.CrossCursor
        QTest.mousePress(orbit, left, pos=project(10, 10))
        assert orbit._area_anchor == (10, 10)
        assert orbit.area_pointer == (10, 10)
        QTest.mouseMove(orbit, project(11, 11))
        assert orbit.area_rectangle == ((10, 10), (11, 10), (11, 11), (10, 11))
        end = project(40, 30)
        QTest.mouseMove(orbit, end)
        assert orbit.area_rectangle == ((10, 10), (40, 10), (40, 30), (10, 30))
        assert orbit._area_overlay.isVisible()
        drawing = orbit.grab().toImage()
        assert drawing.pixelColor(project(28, 27)) != drawing.pixelColor(project(45, 27))
        assert window.grab().save(str(tmp_path / f"{mode}_rectangle_window.png"))
        QTest.mouseRelease(orbit, left, pos=end)
        assert not orbit.area_mode
        assert len(view.frames) == 1
        assert groups.tree.currentItem().childCount() == 2

        QTest.mouseClick(orbit, left, ctrl, pos=project(16, 16))
        assert {part.specimen.name for part in view.scene.selectedItems()} == {"A", "B"}
        if mode == "FDM":
            revision = window.orca_slicer_controls.preview_revision
        end = drag((16, 16), (31, 26), ctrl)
        QTest.mouseRelease(orbit, left, ctrl, pos=end)
        assert positions() == {"A": (29, 24), "B": (41, 28), "C": (75, 50)}
        if mode == "FDM":
            assert window.orca_slicer_controls.preview_revision > revision
        frame = groups.slice_placements[-1]
        assert (frame.x, frame.y) == (25, 20)

        groups._refresh(keep_framing=True)
        assert (groups.slice_placements[-1].x, groups.slice_placements[-1].y) == (25, 20)
        end = drag((31, 26), (36, 26))
        QTest.mouseRelease(orbit, left, pos=end)
        assert positions() == {"A": (34, 24), "B": (41, 28), "C": (75, 50)}
        assert groups.slice_placements[-1].x == 25

        view.group_move_toggle.click()
        end = drag((36, 26), (46, 26))
        QTest.mouseRelease(orbit, left, pos=end)
        assert positions() == {"A": (44, 24), "B": (51, 28), "C": (75, 50)}
        assert groups.slice_placements[-1].x == 35

        view.group_move_toggle.click()
        groups.tree.setCurrentItem(None)
        QTest.mouseMove(orbit, project(60, 33))
        assert orbit.cursor().shape() == Qt.CursorShape.SizeAllCursor
        QTest.mouseClick(orbit, left, pos=project(60, 33))
        assert groups.tree.currentItem().childCount() == 2
        assert orbit.selected_area == groups.tree.indexOfTopLevelItem(groups.tree.currentItem())
        assert orbit._area_overlay.isVisible()

        end = drag((60, 33), (64, 38))
        assert orbit.cursor().shape() == Qt.CursorShape.SizeAllCursor
        assert orbit._area_preview[0] == (39, 25)
        assert groups.slice_placements[-1].x == 39
        assert positions() == {"A": (48, 29), "B": (55, 33), "C": (75, 50)}
        QTest.mouseRelease(orbit, left, pos=end)
        assert positions() == {"A": (48, 29), "B": (55, 33), "C": (75, 50)}
        assert (groups.slice_placements[-1].x, groups.slice_placements[-1].y) == (39, 25)

        drag((63, 35), (70, 35))
        assert positions()["A"] == (55, 29)
        QTest.mouseRelease(orbit, left, pos=project(96, 35))
        assert positions() == {"A": (48, 29), "B": (55, 33), "C": (75, 50)}
        assert groups.slice_placements[-1].x == 39

        QTest.mouseMove(orbit, project(69, 45))
        assert orbit.cursor().shape() == Qt.CursorShape.SizeFDiagCursor
        QTest.mouseMove(orbit, project(39, 45))
        assert orbit.cursor().shape() == Qt.CursorShape.SizeBDiagCursor
        end = drag((69, 45), (73, 54))
        assert orbit.cursor().shape() == Qt.CursorShape.SizeFDiagCursor
        assert orbit._area_preview[2] == (73, 54)
        QTest.qWait(250)
        assert window.grab().save(str(tmp_path / f"{mode}_resize_area.png"))
        QTest.mouseRelease(orbit, left, pos=end)
        frame = groups.slice_placements[-1]
        assert (frame.x, frame.y, *frame.specimen.size[:2]) == pytest.approx((39, 25, 34, 29))
        assert positions() == {"A": (48, 29), "B": (55, 33), "C": (75, 50)}
        assert groups.frame_fields["width"].value() == 34
        assert groups.frame_fields["depth"].value() == 29

        end = drag((73, 54), (105, 60))
        QTest.mouseRelease(orbit, left, pos=end)
        assert groups.frame_fields["width"].value() == 34
        assert "inside the printable area" in window.status.text()
        QTest.mouseMove(orbit, project(90, 70))
        assert orbit.cursor().shape() == Qt.CursorShape.OpenHandCursor

        drawn_frame_group = groups.tree.currentItem()
        groups._append(drawn_frame_group, [SlaSpecimen("D", (0, 0, 0), (5, 5, 5), None, False)])
        assert groups.slice_placements is not None
        frame = groups.slice_placements[-1]
        part = next(p for p in groups.slice_placements if p.specimen.name == "D")
        assert part.group == frame.group
        wall = groups.frame_fields["wall"].value()
        assert frame.x + wall <= part.x <= frame.x + frame.specimen.size[0] - part.specimen.size[0] - wall
        assert frame.y + wall <= part.y <= frame.y + frame.specimen.size[1] - part.specimen.size[1] - wall
        item = next(part for part in view.parts if part.specimen.name == "D")
        view.move_parts({item: item.pos()}, item, QPointF(-100, 0))
        assert positions()["D"] == (part.x, part.y)
        assert "inside its group boundary" in window.status.text()

        groups.tree.setCurrentItem(group)
        groups.frame_toggle.click()
        assert groups.slice_placements is not None
        regular_frame = next(frame for frame in groups._frames if frame.group == 0)
        part = next(p for p in groups.placements if p.specimen.name == "C")
        assert part.group == regular_frame.group
        assert regular_frame.x < part.x < regular_frame.x + regular_frame.specimen.size[0] - part.specimen.size[0]
        assert regular_frame.y < part.y < regular_frame.y + regular_frame.specimen.size[1] - part.specimen.size[1]

        groups._append(drawn_frame_group, [SlaSpecimen("Oversized", (0, 0, 0), (50, 30, 5), None, False)])
        assert groups.slice_placements is None
        assert "No room for Oversized inside its group boundary" in window.status.text()
        assert not next(part for part in view.parts if part.specimen.name == "Oversized").isVisible()
        groups.frame_fields["width"].setValue(55)
        groups.frame_fields["depth"].setValue(42)
        assert groups.slice_placements is not None
        assert next(part for part in view.parts if part.specimen.name == "Oversized").isVisible()
        assert window.grab().save(str(tmp_path / f"{mode}_framed_groups.png"))
    finally:
        view.group_move_toggle.setChecked(False)
        view.bind_resolution_preference(previous[2])
        groups.clear()
        groups.set_bed(*previous[:2])
        view.reset_camera()
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_group_rename_stays_inside_the_name_cell(window, mode, monkeypatch, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        monkeypatch.setattr(window.orca_slicer_controls, "_load_configured_executable", lambda: None)
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    tree = groups.tree

    def name_editor():
        QTest.qWait(30)
        return next(editor for editor in tree.findChildren(QLineEdit) if editor.isVisible())

    try:
        groups.clear()
        group = groups._new_group()
        index = tree.model().index(0, 0)
        QTest.qWait(30)
        cell = tree.visualRect(index)
        assert tree.isVisible() and not cell.isEmpty()
        name = QPoint(cell.left() + 18, cell.center().y())
        QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=name)
        QTest.mouseDClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=name)
        editor = name_editor()
        assert editor.window() is window
        assert editor.parentWidget() is tree.viewport()
        assert editor.geometry() == tree.visualRect(index)
        assert editor.accessibleName() == "Group name"

        editor.selectAll()
        QTest.keyClicks(editor, "Long group name stays in the same row while editing")
        assert editor.geometry() == tree.visualRect(index)
        assert window.grab().save(str(tmp_path / f"{mode}_inline_group_rename.png"))
        QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.qWait(30)
        assert group.text(0) == "Long group name stays in the same row while editing"

        QTest.keyClick(tree, Qt.Key.Key_F2)
        editor = name_editor()
        editor.selectAll()
        QTest.keyClicks(editor, "Discard this edit")
        QTest.keyClick(editor, Qt.Key.Key_Escape)
        QTest.qWait(30)
        assert group.text(0) == "Long group name stays in the same row while editing"
        assert not any(editor.isVisible() for editor in tree.findChildren(QLineEdit))
    finally:
        groups.clear()
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
@pytest.mark.parametrize("framed", [False, True], ids=["outline", "printed-frame"])
def test_dragging_an_automatic_group_outline_moves_all_members(window, mode, framed, monkeypatch, tmp_path):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = controls.view
    orbit = view.orbit
    previous = controls.printer_name, controls.bed, view.snap_toggle.isChecked(), view.snap_step.value()
    try:
        controls.clear()
        controls.set_bed("Test", SlaBed(0, 0, 100, 100, 100))
        controls.add_specimen(SlaSpecimen("Other", (0, 0, 0), (5, 5, 5), None, False))
        group = controls._new_group()
        controls._append(group, [
            SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False) for name in ("A", "B")
        ])
        if framed:
            controls.frame_toggle.click()
        view.snap_toggle.setChecked(True)
        view.snap_step.setValue(1)
        QTest.qWait(40)
        view.set_camera((0, 0, 1), (0, 1, 0))
        view.group_move_toggle.setChecked(False)
        index = controls.tree.indexOfTopLevelItem(group)
        bounds = view.group_label_bounds()[index]

        def project(x, y):
            points, _ = orbit.current_frame().project([(x, y, 0)])
            return QPointF(*points[0]).toPoint()

        start = project(bounds.right(), -bounds.top())
        end = project(bounds.right() + 12, -bounds.top() + 9)
        original = {part.specimen.name: part.pos() for part in view.parts}
        QTest.mouseMove(orbit, start)
        assert orbit.cursor().shape() == Qt.CursorShape.SizeAllCursor
        QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(orbit, end)
        assert orbit._area_drag.index == index
        assert view.group_label_bounds()[index].left() == pytest.approx(bounds.left() + 12)
        assert view.group_label_bounds()[index].top() == pytest.approx(bounds.top() - 9)
        for part in view.group_parts(index):
            assert part.pos() == original[part.specimen.name] + QPointF(12, -9)
        assert view.parts[0].pos() == original["Other"]
        QTest.keyClick(orbit, Qt.Key.Key_Escape)
        assert {part.specimen.name: part.pos() for part in view.parts} == original
        QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=end)

        QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(orbit, end)
        QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=end)
        controls._refresh(keep_framing=True)
        assert view.group_label_bounds()[index].left() == pytest.approx(bounds.left() + 12)
        assert view.group_label_bounds()[index].top() == pytest.approx(bounds.top() - 9)
        for part in view.group_parts(index):
            assert part.pos() == original[part.specimen.name] + QPointF(12, -9)
        assert view.parts[0].pos() == original["Other"]
        assert view.grab().save(str(tmp_path / f"{mode}_group_drag.png"))
    finally:
        view.snap_toggle.setChecked(previous[2])
        view.snap_step.setValue(previous[3])
        controls.clear()
        controls.set_bed(*previous[:2])
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_printing_objects_footer_tracks_shared_library(window, monkeypatch, mode):
    import pyvista as pv
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QDropEvent
    from PySide6.QtTest import QSignalSpy, QTest
    from services.workspace_objects import snapshot_surface
    from ui_components.orca_slicer_controls import OrcaSlicerControls
    from ui_components.printing_objects_list import PrintingObjectsList

    entries = [("one", "First object"), ("two", "Second object")]
    monkeypatch.setattr(window.workspace_objects, "entries", lambda: list(entries))
    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)

    page = window.stacked_widget.currentWidget()
    layout = page.widget().layout()
    meta = window.page_meta[mode]
    sections = meta["inspector_sections"]
    slicer = window.orca_slicer_controls if mode == "FDM" else window.sla_slicer_controls
    plate_controls = slicer.groups if mode == "FDM" else slicer.plate
    assert sections["plate"].isAncestorOf(plate_controls.tree)
    assert sections["plate"].isAncestorOf(plate_controls.specimen_gap)
    assert sections["parameters"].isAncestorOf(slicer.parameter_profiles)
    assert sections["supports"].isAncestorOf(slicer.support)
    assert not sections["supports"].isChecked()
    group = meta["inspector_footer"]
    listing = group.findChild(PrintingObjectsList)
    assert layout.itemAt(layout.count() - 2).widget() is group
    assert layout.itemAt(layout.count() - 1).spacerItem()
    assert listing.isHidden()
    QTest.mouseClick(group, Qt.MouseButton.LeftButton, pos=QPoint(12, 10))
    assert not listing.isHidden()
    assert [listing.topLevelItem(row).text(0) for row in range(listing.topLevelItemCount())] == [
        "First object", "Second object",
    ]

    saved = {
        key: snapshot_surface(pv.Cube().triangulate(), name, "Normal", {}).value
        for key, name in entries
    }
    monkeypatch.setattr(window.workspace_objects, "get", saved.get)
    sla = window.sla_slicer_controls.plate if mode == "SLA" else None
    plate = sla.view if sla is not None else window.orca_slicer_controls.plate
    first = listing.topLevelItem(0)
    button = listing.itemWidget(first, 1)
    assert button.width() == button.height() == listing.fontMetrics().height()
    assert not button.icon().isNull()
    original_size = window.size()
    window.resize(1120, 700)
    # Let a newly opened FDM workflow restore its profile before enabling supports.
    QTest.qWait(30)
    support_index = slicer.support.currentIndex()
    slicer.support.setCurrentIndex(slicer.support.findData("1"))
    window.status_notifications.mark_read()
    QTest.qWait(400)
    bar = page.verticalScrollBar()
    range_changes = QSignalSpy(bar.rangeChanged)
    viewport_size = page.viewport().size()
    support_messages = []

    def record_support_message():
        if not plate_controls.summary.isHidden():
            support_messages.append(plate_controls.summary.text())

    plate_controls.plan_changed.connect(record_support_message)
    mime = listing.mimeData([listing.topLevelItem(1)])

    class ObjectDrop(QDropEvent):
        def source(self):
            return listing

    drop = ObjectDrop(QPointF(50, 50), Qt.DropAction.CopyAction, mime,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    try:
        assert bar.maximum() > 0
        bar.setValue(bar.maximum())
        scroll_changes = QSignalSpy(bar.valueChanged)
        footer_position = group.mapTo(page.viewport(), QPoint())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert plate.eventFilter(plate.orbit, drop)
        assert drop.isAccepted()
        for _ in range(250):
            if len(plate.parts) == 2 and not plate_controls._pending_supports:
                break
            QTest.qWait(20)
        assert [part.specimen.name for part in plate.parts] == ["First object", "Second object"]
        assert "Building supports for each specimen..." in support_messages
        assert not plate_controls._pending_supports
        QTest.qWait(20)
        assert scroll_changes.count() == 0
        assert range_changes.count() == 0
        assert page.viewport().size() == viewport_size
        assert group.mapTo(page.viewport(), QPoint()) == footer_position
    finally:
        plate_controls.plan_changed.disconnect(record_support_message)
        slicer.support.setCurrentIndex(support_index)
        window.resize(original_size)
        if sla is not None:
            sla.tree.clear()
            sla._refresh()
        else:
            window.orca_slicer_controls.groups.clear()
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)

    entries[:] = [("two", "Second object"), ("three", "Third object")]
    window._refresh_workspace_object_list()
    assert [listing.topLevelItem(row).text(0) for row in range(listing.topLevelItemCount())] == [
        "Second object", "Third object",
    ]
    QTest.mouseClick(group, Qt.MouseButton.LeftButton, pos=QPoint(12, 10))
    assert listing.isHidden()


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_printing_object_drops_target_the_group_under_the_pointer(window, mode, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtTest import QTest
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls
    from ui_components.printing_objects_list import PrintingObjectsList

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = controls.view
    tree = controls.tree
    listing = window.page_meta[mode]["inspector_footer"].findChild(PrintingObjectsList)
    listing.set_entries([("saved", "Library specimen")])
    mime = listing.mimeData([listing.topLevelItem(0)])
    prepared = []
    specimen = SlaSpecimen("Library specimen", (0, 0, 0), (4, 4, 4), None, False)
    monkeypatch.setattr(window, "prepare_library_plate_specimen", lambda identifier, commit: prepared.append((identifier, commit)))

    class ObjectDrop(QDropEvent):
        def source(self):
            return listing

    class ObjectDragEnter(QDragEnterEvent):
        def source(self):
            return listing

    def drop_at(position):
        return ObjectDrop(position, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)

    previous = controls.printer_name, controls.bed
    try:
        controls.clear()
        controls.set_bed("Test bed", SlaBed(0, 0, 100, 80, 100))
        unrelated = controls._new_group()
        controls._commit_area("frame", ((50, 25), (90, 25), (90, 65), (50, 65)))
        target = tree.topLevelItem(1)
        tree.setCurrentItem(unrelated)
        QTest.qWait(40)

        for drop_on_child in (False, True):
            row = target.child(0) if drop_on_child else target
            drop = drop_at(QPointF(tree.visualItemRect(row).center()))
            enter = ObjectDragEnter(drop.position().toPoint(), Qt.DropAction.CopyAction, mime,
                                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QCoreApplication.sendEvent(tree.viewport(), enter)
            assert enter.isAccepted()
            QCoreApplication.sendEvent(tree.viewport(), drop)
            assert drop.isAccepted()
            identifier, commit = prepared.pop()
            assert identifier == "saved"
            tree.setCurrentItem(unrelated)
            commit(specimen)
            assert target.child(target.childCount() - 1).text(0) == specimen.name
        assert target.childCount() == 2

        tree.setCurrentItem(unrelated)
        controls.show_plate(reset_camera=False)
        window._set_viewport_view("Top")
        projected, _ = view.orbit.current_frame().project([(70, 45, 0)])
        drop = drop_at(QPointF(*projected[0]))
        assert view.eventFilter(view.orbit, drop)
        assert drop.isAccepted()
        _, commit = prepared.pop()
        commit(specimen)
        assert target.childCount() == 3
        assert unrelated.childCount() == 0

        tree.setCurrentItem(unrelated)
        projected, _ = view.orbit.current_frame().project([(20, 20, 0)])
        drop = drop_at(QPointF(*projected[0]))
        assert view.eventFilter(view.orbit, drop)
        _, commit = prepared.pop()
        commit(specimen)
        assert tree.topLevelItem(2).text(0) == specimen.name
        assert target.childCount() == 3
        assert unrelated.childCount() == 0

        controls.add_library_object("saved")
        _, pending_commit = prepared.pop()
        controls.clear()
        pending_commit(specimen)
        assert tree.topLevelItemCount() == 0
    finally:
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
@pytest.mark.parametrize("drop", [False, True], ids=["object-button", "plate-drop"])
def test_add_group_shows_objects_inside_its_outline(window, mode, drop, monkeypatch, tmp_path):
    import pyvista
    from PySide6.QtCore import QCoreApplication, QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton
    from services.sla_plate import SlaBed
    from services.workspace_objects import snapshot_surface
    from tests.qt_runtime_isolation import drain_qt_runtime
    from ui_components.orca_slicer_controls import OrcaSlicerControls
    from ui_components.printing_objects_list import PrintingObjectsList

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = controls.view
    previous = controls.printer_name, controls.bed
    meta = window.page_meta[mode]
    previous_profile = controls.profile
    footer = meta["inspector_footer"]
    old_expansion = footer.isChecked()
    saved = snapshot_surface(pyvista.Cube(x_length=39, y_length=5, z_length=4).triangulate(),
                             "Saved specimen", "Normal", {}).value
    monkeypatch.setattr(window.workspace_objects, "get", lambda key: saved if key == "saved" else None)
    try:
        controls.clear()
        controls.set_bed("Test", SlaBed(0, 0, 40, 30, 100))
        if mode == "SLA":
            controls.set_profile(SimpleNamespace(bed_shape="0x0,40x0,40x30,0x30", max_print_height="100"))
        footer.setChecked(True)
        listing = footer.findChild(PrintingObjectsList)
        listing.set_entries([("saved", "Saved specimen")])
        add_group = next(button for button in controls.findChildren(QPushButton) if button.text() == "Add Group")
        QTest.mouseClick(add_group, Qt.MouseButton.LeftButton)
        group = controls.tree.currentItem()
        assert group.text(0) == "Group 1"
        assert not view.parcels
        controls.show_plate(reset_camera=False)
        view.set_camera((0, 0, 1), (0, 1, 0))
        if drop:
            mime = listing.mimeData([listing.topLevelItem(0)])
            args = (Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            position = view.orbit.rect().center()

            class ObjectDragEnter(QDragEnterEvent):
                def source(self):
                    return listing

            class ObjectDrop(QDropEvent):
                def source(self):
                    return listing

            QCoreApplication.sendEvent(view.orbit, ObjectDragEnter(position, *args))
            event = ObjectDrop(QPointF(position), *args)
            QCoreApplication.sendEvent(view.orbit, event)
            assert event.isAccepted()
        else:
            QTest.mouseClick(listing.itemWidget(listing.topLevelItem(0), 1), Qt.MouseButton.LeftButton)
        drain_qt_runtime()

        assert controls.tree.topLevelItemCount() == 1
        assert group.child(0).text(0) == "Saved specimen"
        part, = view.group_parts(0)
        assert part.positioned and part.isVisible()
        assert view._parcel_regions[0].contains(part.sceneBoundingRect().center())
        drawing, = view.orbit._part_drawings(view.parts, exact=True)
        assert any(chunk.faces.size for chunk, _, _ in drawing.meshes())
        assert not view.problem
        assert controls.slice_placements is not None
        assert view.grab().save(str(tmp_path / f"{mode}_add_group_objects.png"))
    finally:
        footer.setChecked(old_expansion)
        controls.clear()
        controls.set_profile(previous_profile)
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_group_labels_and_camera_lock(window, mode, monkeypatch, tmp_path):
    from PySide6.QtCore import QAbstractAnimation, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    orbit = view.orbit
    lock = orbit.camera_lock_button
    previous = groups.printer_name, groups.bed
    left = Qt.MouseButton.LeftButton

    def project(x, y, z=0):
        screen, _ = orbit.current_frame().project([(x, y, z)])
        return QPointF(*screen[0]).toPoint()

    def assert_camera(frame):
        current = orbit.current_frame()
        assert current.toward == pytest.approx(frame.toward)
        assert current.up == pytest.approx(frame.up)
        assert current.focus == pytest.approx(frame.focus)
        assert current.scale == pytest.approx(frame.scale)

    try:
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        group = groups._new_group()
        groups._append(group, [SlaSpecimen("A", (0, 0, 0), (5, 5, 5), None, False)])
        view.set_camera((0, -1, 1), (0, 0, 1))
        window.activateWindow()
        QTest.qWait(60)
        orbit._zoom_at(1.25, QPointF(orbit.rect().center()))
        orbit._pan(14, -12)
        camera = orbit.current_frame()
        for pen in (groups.draw_group_button, groups.draw_frame_button):
            pen.click()
            assert orbit.area_mode
            assert_camera(camera)
            groups.tree.setFocus()
            QApplication.processEvents()
            QTest.keyClick(groups.tree, Qt.Key.Key_Escape)
            assert not orbit.area_mode and not pen.isChecked()

        view.set_camera((0, 0, 1), (0, 1, 0))
        camera = orbit.current_frame()
        QTest.mouseClick(lock, left)
        assert orbit.camera_locked
        assert lock.isVisible() and lock.parentWidget() is view
        assert lock.x() < 20 and lock.y() > orbit.geometry().bottom()
        hint = view.camera_unlock_hint
        assert hint.isHidden()
        QTest.qWait(40)
        orbit_bounds, lock_bounds = orbit.geometry(), lock.geometry()
        with monkeypatch.context() as labels:
            labels.setattr(window, "current_language", "TR" if mode == "SLA" else "EN")
            QTest.mouseClick(window.view_buttons["Front"], left)
            assert hint.isVisible()
            assert hint.text() == ("Ekran kilidini a\u00e7" if mode == "SLA" else "Unlock the view")
            assert hint.animation.state() == QAbstractAnimation.State.Running
            start = hint.animation.currentValue()
            hint.animation.setCurrentTime(hint.animation.duration() // 2)
            assert hint.animation.currentValue() < start
            assert orbit.geometry() == orbit_bounds and lock.geometry() == lock_bounds
            assert view.grab().save(str(tmp_path / f"{mode}_camera_unlock_hint.png"))
            hint.animation.setCurrentTime(hint.animation.totalDuration())
            assert hint.isHidden()
            window._roll_viewport_view(20)
            assert hint.isVisible()
        view.reset_camera()
        start = project(65, 65)
        for button in (left, Qt.MouseButton.RightButton):
            QTest.mousePress(orbit, button, pos=start)
            QTest.mouseMove(orbit, start + QPoint(42, 24))
            QTest.mouseRelease(orbit, button, pos=start + QPoint(42, 24))
        QTest.keyClick(orbit, Qt.Key.Key_Plus)
        assert_camera(camera)

        part = view.parts[0]
        origin = part.pos()
        start = project(part.x() + 2.5, -part.y() + 2.5, 5)
        QTest.mousePress(orbit, left, pos=start)
        QTest.mouseMove(orbit, start + QPoint(50, -35))
        QTest.mouseRelease(orbit, left, pos=start + QPoint(50, -35))
        assert part.pos() != origin
        assert_camera(camera)
        groups._commit_area("frame", ((55, 30), (85, 30), (85, 60), (55, 60)))
        area = groups.tree.currentItem()
        assert area.text(0) == "Group 2"
        assert "Group 2" in [label[0] for label in orbit._group_labels(orbit.current_frame())]
        area.setText(0, "Frame A")
        assert "Frame A" in [label[0] for label in orbit._group_labels(orbit.current_frame())]
        assert_camera(camera)
        assert view.grab().save(str(tmp_path / f"{mode}_group_labels_and_lock.png"))

        QTest.mouseClick(lock, left)
        assert not orbit.camera_locked
        assert hint.isHidden()
        assert hint.animation.state() == QAbstractAnimation.State.Stopped
        assert_camera(camera)
        window._set_viewport_view("Front")
        assert orbit.current_frame().toward != pytest.approx(camera.toward)
    finally:
        lock.setChecked(False)
        groups.clear()
        groups.set_bed(*previous)
        view.reset_camera()
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


def test_fdm_plate_shares_resolution_and_support_tools(window, tmp_path, monkeypatch):
    from time import monotonic

    import pyvista
    from PySide6.QtTest import QTest

    from services.fdm_plate import OrcaBed, stage_fdm_plate
    from services.sla_plate import capture_specimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)

    select_mode(window, "fdm", "FDM")
    QTest.qWait(0)  # Process queued navigation before selecting the G-code workflow.
    _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls
    groups = controls.groups
    view = groups.view
    previous_resolution = view.resolution_slider.value()
    monkeypatch.setattr(view._resolution_settings, "setValue", lambda *_: None)
    monkeypatch.setattr(controls.parameter_profiles, "record", lambda *_: None)
    bed = OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100)
    groups.set_bed("Test printer", bed)
    try:
        model = pyvista.Cube(x_length=5, y_length=5, z_length=4)
        groups._new_group()
        groups.add_specimen(capture_specimen("Specimen", None, model))
        groups.frame_toggle.click()
        controls.show_plate()
        view.layout().activate()
        QTest.qWait(30)
        view.resolution_field.setValue(40)
        assert view.resolution_slider.value() == 40
        bar = window.feature_workbench.command_bar
        remove = window.feature_workbench.remove_button
        slider = view.resolution_slider
        stepper = view.resolution_field
        label = view.resolution_controls.layout().itemAt(0).widget()
        assert view.resolution_controls.isVisible()
        assert label.text() == "Res"
        objects = window.workspace_objects_control
        assert stepper.mapTo(bar, stepper.rect().topRight()).x() < objects.mapTo(bar, objects.rect().topLeft()).x()
        assert label.mapTo(bar, label.rect().topRight()).x() < slider.mapTo(bar, slider.rect().topLeft()).x()
        assert slider.mapTo(bar, slider.rect().topRight()).x() < stepper.mapTo(bar, stepper.rect().topLeft()).x()
        assert slider.mapTo(bar, slider.rect().center()).y() == pytest.approx(
            remove.mapTo(bar, remove.rect().center()).y(), abs=2,
        )

        controls.support.setCurrentIndex(controls.support.findData("1"))
        controls.support_fields["count"].setValue(2)
        deadline = monotonic() + 5
        while groups.slice_placements is None and monotonic() < deadline:
            QTest.qWait(25)
        assert groups.slice_placements is not None, groups.summary.text()
        part, frame = groups.slice_placements
        assert part.specimen.source.profile["support_count"] == 2
        assert frame.specimen.name.endswith(" Frame")
        assert stage_fdm_plate(tmp_path / "fdm.3mf", groups.slice_placements) > 12

        deadline = monotonic() + 5
        while not controls.pick_support.isEnabled() and monotonic() < deadline:
            QTest.qWait(25)
        assert controls.pick_support.isEnabled()
        controls.pick_support.click()
        assert view.orbit.elevation == -90
        edges, _ = view.orbit._pick_projection(view.orbit.current_frame())
        assert not edges.isEmpty()
        assert view.grab().save(str(tmp_path / "fdm_shared_plate_tools.png"))
    finally:
        controls.support.setCurrentIndex(controls.support.findData("profile"))
        groups.clear()
        _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
        groups.set_bed("", None)
        view._set_resolution(previous_resolution)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_plate_group_header_arranges_only_its_members(window, mode, tmp_path, monkeypatch):
    import pyvista
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    from services.fdm_plate import OrcaBed
    from services.sla_plate import capture_specimen

    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        monkeypatch.setattr(window.orca_slicer_controls, "initial_load", False)
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
        QTest.qWait(50)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    previous = groups.printer_name, groups.bed, groups.specimen_gap.value()
    section = window.page_meta[mode]["inspector_sections"]["plate"]
    was_expanded = section.isChecked()
    try:
        section.setChecked(True)
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        groups.specimen_gap.setValue(3)
        original = groups._new_group()
        cube = pyvista.Cube(x_length=5, y_length=5, z_length=5)
        groups._append(original, [capture_specimen(name, None, cube) for name in ("Other", "A", "B")])
        for part, (x, y) in zip(view.parts, ((5, 5), (55, 20), (45, 35))):
            part.setPos(x, -y)
        view._refresh()
        groups._commit_area("group", ((40, 15), (70, 15), (70, 45), (40, 45)))
        target = groups.tree.currentItem()
        assert target.childCount() == 2
        button = groups.tree.itemWidget(target, 1)
        assert button.isEnabled() and not button.icon().isNull()
        assert groups.tree.itemWidget(target.child(0), 1) is None
        assert groups.tree.itemWidget(original, 1).isEnabled()

        def coordinates():
            return {p.specimen.name: (p.x, p.y) for p in view.positions}

        groups.page.ensureWidgetVisible(groups.tree)
        groups.tree.scrollToItem(target)
        QTest.qWait(40)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert coordinates() == {"Other": (5, 5), "A": (48.5, 27.5), "B": (56.5, 27.5)}
        assert "Arranged specimens" in window.status.text()
        QTest.qWait(80)
        groups.page.ensureWidgetVisible(groups.tree)
        assert groups.tree.isVisible()
        assert groups.tree.grab().save(str(tmp_path / f"{mode}_group_actions.png"))

        groups.frame_toggle.click()
        frame = groups._frames[0]
        button.click()
        arranged = coordinates()
        assert arranged["Other"] == (5, 5)
        assert arranged["A"] == pytest.approx((48.5, 27.5))
        assert arranged["B"] == pytest.approx((56.5, 27.5))
        assert groups._frames[0] == frame
        groups.specimen_gap.setValue(50)
        warning = []

        def capture_warning():
            box = QApplication.activeModalWidget()
            if isinstance(box, QMessageBox):
                saved = box.grab().save(str(tmp_path / f"{mode}_arrange_warning.png"))
                warning.append((box.icon(), box.windowTitle(), box.text(), saved))
                box.accept()

        with monkeypatch.context() as language:
            language.setattr(window, "current_language", "TR" if mode == "SLA" else "EN")
            timer = QTimer(window)
            timer.setSingleShot(True)
            timer.timeout.connect(capture_warning)
            timer.start(0)
            button.click()
            timer.stop()
        if mode == "SLA":
            title = "Grubu Düzenle"
            message = f"{target.text(0)} grubundaki tüm numuneleri yerleştirmek için yeterli alan yok."
        else:
            title = "Arrange Group"
            message = f"Not enough room to arrange all specimens in {target.text(0)}."
        assert warning == [(QMessageBox.Icon.Warning, title, message, True)]
        assert window.status.text() == message
        assert f"[WARNING] {message}" in window.status_notifications.history_text()
        assert coordinates() == arranged
        window.status_notifications.mark_read()

        groups._move(-1)
        assert groups.tree.topLevelItem(0) is target
        assert groups.tree.itemWidget(target, 1).isEnabled()
    finally:
        section.setChecked(was_expanded)
        groups.clear()
        groups.specimen_gap.setValue(previous[2])
        groups.set_bed(*previous[:2])
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_arrange_compact_fixed_frame_packs_largest_specimen_first(window, mode, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaFrameSize, SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
        QTest.qWait(40)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    previous = groups.printer_name, groups.bed, groups.specimen_gap.value()
    section = window.page_meta[mode]["inspector_sections"]["plate"]
    was_expanded = section.isChecked()
    try:
        groups.clear()
        section.setChecked(True)
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        groups.specimen_gap.setValue(0.5)
        group = groups._new_group()
        groups._append(group, [
            SlaSpecimen(name, (0, 0, 0), size, None, False)
            for name, size in (("A", (3, 4, 4)), ("B", (3, 4, 4)), ("Large", (8, 7, 4)))
        ])
        groups._set_frame_size(SlaFrameSize(width=13.6, depth=11.6))
        frame, = groups._frames
        before = view.positions
        button = groups.tree.itemWidget(group, 1)
        groups.page.ensureWidgetVisible(button)
        QTest.qWait(40)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert "Arranged specimens" in window.status.text()
        assert not view.problem
        assert view.positions != before
        assert groups._frames == (frame,)
        assert [group.child(i).text(0) for i in range(group.childCount())] == ["A", "B", "Large"]
        region = view._group_interiors[0].boundingRect()
        footprints = [part.rect().translated(part.pos()) for part in view.parts]
        assert all(region.contains(rect) for rect in footprints)
        assert not any(a.intersects(b) for index, a in enumerate(footprints) for b in footprints[index + 1:])
        assert groups.slice_placements is not None
    finally:
        section.setChecked(was_expanded)
        groups.clear()
        groups.specimen_gap.setValue(previous[2])
        groups.set_bed(*previous[:2])
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_adding_to_an_unframed_group_keeps_members_together_on_the_plate(window, mode, monkeypatch, tmp_path):
    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaSpecimen
    from ui_components.orca_slicer_controls import OrcaSlicerControls

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    groups = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    view = groups.view
    previous = groups.printer_name, groups.bed
    specimen = SlaSpecimen("A2", (0, 0, 0), (5, 5, 5), None, False)
    monkeypatch.setattr(window, "prepare_library_plate_specimen", lambda identifier, commit: commit(specimen))
    try:
        groups.clear()
        groups.set_bed("Test", OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100))
        target = groups._new_group()
        groups.add_specimen(SlaSpecimen("A1", (0, 0, 0), (5, 5, 5), None, False))
        other = groups._new_group()
        groups.add_specimen(SlaSpecimen("B1", (0, 0, 0), (5, 5, 5), None, False))
        previous_positions = {part.specimen.name: part.pos() for part in view.parts}

        groups.tree.setCurrentItem(target)
        groups.add_library_object("saved")
        assert [target.child(i).text(0) for i in range(target.childCount())] == ["A1", "A2"]
        assert other.childCount() == 1
        original, added = view.group_parts(0)
        unrelated, = view.group_parts(1)
        assert original.pos() == previous_positions["A1"]
        assert unrelated.pos() == previous_positions["B1"]
        assert added.x() == original.x()
        assert original.y() - added.y() == pytest.approx(5 + groups.specimen_gap.value())
        assert view._parcel_regions[0].contains(added.sceneBoundingRect().center())
        midpoint = (original.sceneBoundingRect().center() + added.sceneBoundingRect().center()) / 2
        assert view._parcel_regions[0].contains(midpoint)
        assert not view._parcel_regions[0].contains(unrelated.sceneBoundingRect().center())
        assert added.isVisible() and not view.problem
        view.set_camera((0, 0, 1), (0, 1, 0))
        assert view.grab().save(str(tmp_path / f"{mode}_group_members.png"))

        added.setPos(unrelated.x() + 25, original.y())
        view._refresh()
        assert view._parcel_regions[0].contains(added.sceneBoundingRect().center())
        assert not view._parcel_regions[0].contains(unrelated.sceneBoundingRect().center())
    finally:
        groups.clear()
        groups.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


@pytest.mark.parametrize("mode", ["FDM", "SLA"])
def test_group_numbers_print_on_a_connected_corner_tab(window, mode, monkeypatch, tmp_path):
    from xml.etree import ElementTree
    from zipfile import ZipFile

    import pyvista
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from localization import UI_LABELS
    from services.fdm_plate import stage_fdm_plate
    from services.plate_frame_number import FRAME_NUMBER_CORNERS
    from services.sla_plate import SlaBed, capture_specimen, stage_sla_plate
    from ui_components.orca_slicer_controls import OrcaSlicerControls
    from ui_components.sla_plate_controls import _FRAME_NUMBER_ROLE

    monkeypatch.setattr(OrcaSlicerControls, "_load_configured_executable", lambda self: None)
    select_mode(window, mode.lower(), mode)
    if mode == "FDM":
        _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    controls = window.orca_slicer_controls.groups if mode == "FDM" else window.sla_slicer_controls.plate
    previous = controls.printer_name, controls.bed
    size = window.size()
    section = window.page_meta[mode]["inspector_sections"]["plate"]
    expanded = section.isChecked()
    try:
        window.resize(window.minimumSize())
        controls.clear()
        controls.set_bed("Test", SlaBed(0, 0, 100, 80, 100))
        section.setChecked(True)
        first = controls._new_group()
        controls.add_specimen(capture_specimen("A", None, pyvista.Cube(x_length=5, y_length=5, z_length=4)))
        controls.frame_toggle.click()
        QTest.qWait(40)
        toggle = controls.print_frame_number
        fields = controls.frame_number_fields
        assert toggle.isVisible() and not toggle.isChecked()
        assert not fields["size"].isEnabled()
        controls.page.ensureWidgetVisible(toggle)
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton, pos=QPoint(8, toggle.rect().center().y()))
        baseline_depth = controls._frames[0].specimen.size[1]
        fields["size"].setValue(5)
        thin = controls._frames[0].specimen.source
        thin_volume = pyvista.make_tri_mesh(thin.vertices, thin.faces).volume
        assert controls._frames[0].specimen.size[1] > baseline_depth
        fields["stroke"].setValue(0.55)
        thick = controls._frames[0].specimen.source
        assert pyvista.make_tri_mesh(thick.vertices, thick.faces).volume > thin_volume
        fields["relief"].setValue(0.9)
        assert toggle.isChecked() and all(field.isEnabled() for field in fields.values())
        selector = controls.frame_number_corner
        assert selector.isEnabled()
        orbit = controls.view.orbit
        controls.view.set_camera((0, 0, 1), (0, 1, 0))
        for corner in FRAME_NUMBER_CORNERS[1:]:
            selector.setCurrentIndex(selector.findData(corner))
            footprint = controls._frames[0].frame_footprint
            ox, oy = footprint.base_offset
            width, depth = footprint.base_size
            glyphs = [point for contour in footprint.number_faces for point in contour]
            assert all((x > ox + width / 2) == corner.endswith("right") for x, _ in glyphs)
            assert all((y > oy + depth) if corner.startswith("back") else (y < oy) for _, y in glyphs)
            item = controls.view.frames[0]
            [overlay] = orbit._project_frame_numbers(orbit.current_frame(), flat=True)
            world = [(item.x() + x, -item.y() + y, 0) for x, y in footprint.number_faces[0]]
            expected, _ = orbit.current_frame().project(world)
            assert np.array(overlay[0]) == pytest.approx(expected)
        frame, = controls._frames
        assert frame.specimen.size[2] == pytest.approx(1.5)
        assert frame.specimen.size[1] > frame.frame_footprint.base_size[1]
        assert controls.slice_placements is not None
        source = frame.specimen.source
        mesh = pyvista.make_tri_mesh(source.vertices, source.faces)
        assert mesh.is_manifold
        assert mesh.connectivity().cell_data["RegionId"].max() == 0
        assert mesh.bounds.z_max == pytest.approx(1.5)

        if mode == "SLA":
            files = stage_sla_plate(tmp_path, (frame,), None)
            assert pyvista.read(tmp_path / files[0]).bounds.z_max == pytest.approx(1.5)
        else:
            destination = tmp_path / "numbered.3mf"
            assert stage_fdm_plate(destination, (frame,)) == mesh.n_cells
            with ZipFile(destination) as archive:
                model = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
                vertices = model.findall(".//{*}vertex")
                assert max(float(vertex.attrib["z"]) for vertex in vertices) == pytest.approx(1.5)

        controls._commit_area("frame", ((48, 0), (75, 0), (75, 20), (48, 20)))
        second = controls.tree.currentItem()
        assert not toggle.isChecked()
        toggle.click()
        assert selector.currentData() == "auto"
        selector.setCurrentIndex(selector.findData("front_left"))
        drawn = controls._frames[-1]
        assert drawn.frame_footprint is not None
        assert drawn.y >= 0
        assert controls.slice_placements is not None
        controls.tree.setCurrentItem(first)
        assert toggle.isChecked()
        assert selector.currentData() == "back_right"
        assert [fields[key].value() for key in ("size", "stroke", "relief")] == pytest.approx([5, .55, .9])
        first.setText(0, "Renamed group")
        assert first.data(0, _FRAME_NUMBER_ROLE).number == 1
        assert second.data(0, _FRAME_NUMBER_ROLE).number == 2
        controls.set_frame_number_language(UI_LABELS["TR" if mode == "SLA" else "EN"])
        QTest.qWait(60)
        assert controls.frame_editor.grab().save(str(tmp_path / f"{mode}_frame_number.png"))
        assert controls.view.grab().save(str(tmp_path / f"{mode}_number_tab_preview.png"))
        toggle.click()
        assert controls._frames[0].frame_footprint is None
        assert controls._frames[1].frame_footprint is not None
    finally:
        controls.set_frame_number_language(UI_LABELS[window.current_language])
        section.setChecked(expanded)
        window.resize(size)
        controls.clear()
        controls.set_bed(*previous)
        if mode == "FDM":
            _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)


def test_fdm_build_plate_groups_set_part_and_group_gaps(window):
    from services.fdm_plate import OrcaBed
    from services.sla_plate import SlaSpecimen

    select_mode(window, "fdm", "FDM")
    groups = window.orca_slicer_controls.groups
    bed = OrcaBed(((0, 0), (100, 0), (100, 100), (0, 100)), (), 100)
    try:
        groups.set_bed("Test printer", bed)
        groups._new_group()
        for name in ("One", "Two", "Three"):
            if name == "Three":
                groups._new_group()
            groups.add_specimen(SlaSpecimen(name, (0, 0, 0), (5, 5, 5), None, False))
        assert [groups.tree.topLevelItem(index).childCount() for index in range(2)] == [2, 1]
        first, second, third = groups.view.positions
        assert not groups.view.problem
        assert second.x - first.x == 5 + groups.specimen_gap.value()
        assert third.x - second.x == 5 + groups.group_gap.value()
    finally:
        groups.clear()
        groups.set_bed("", None)


def test_fdm_model_generates_and_exports_stl_without_printer(window, monkeypatch, tmp_path):
    from time import monotonic
    from unittest.mock import Mock

    import pyvista as pv
    from PySide6.QtTest import QTest
    from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL

    def wait_for_background():
        deadline = monotonic() + 10
        while window._background_tasks and monotonic() < deadline:
            QTest.qWait(20)
        assert not window._background_tasks, window.status.text()

    select_mode(window, "fdm", "FDM")
    _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
    controls = window.orca_slicer_controls
    monkeypatch.setattr(controls, "initial_load", True)
    load_orca = Mock()
    monkeypatch.setattr(controls, "_load_configured_executable", load_orca)
    assert controls.model.currentData() is None

    source = tmp_path / "source.stl"
    pv.Box(bounds=(0, 4, 0, 3, 0, 2)).triangulate().save(source)
    monkeypatch.setattr("ui_components.fdm_background_operations_mixin.get_open_file_name", lambda *_: str(source))
    window.printing_import_button.click()
    wait_for_background()
    assert window.current_mesh is not None
    assert window.current_model is None

    controls.parameter_inputs["layer_thickness"].setText("0.25")
    controls.parameter_inputs["nozzle_diameter"].setText("0.5")
    window.sticky_generate_btn.click()
    wait_for_background()
    profile = window.current_model.profile["fdm_printing"]
    assert profile["layer_thickness"] == pytest.approx(0.25)
    assert profile["nozzle_diameter"] == pytest.approx(0.5)

    deadline = monotonic() + 2
    while window.workspace_commands.busy() and monotonic() < deadline:
        QTest.qWait(20)
    assert not window.workspace_commands.busy(), window.status.text()
    first_result = window.current_model
    controls.parameter_inputs["layer_thickness"].setText("0.2")
    window.sticky_generate_btn.click()
    wait_for_background()
    assert window.current_model is not first_result, window.status.text()
    assert window.current_model.profile["fdm_layer_metrics"]["layer_count"] == 10

    output = tmp_path / "sliced.stl"
    export_picker = Mock(return_value=(MESH_EXPORT_FORMAT_STL, str(output)))
    monkeypatch.setattr("ui_components.geometry_product_export_mixin.select_mesh_export_path", export_picker)
    monkeypatch.setattr("ui_components.geometry_product_export_mixin.show_export_notification", lambda *_: None)
    stl_action = next(action for action in window.sticky_output_btn.menu().actions()
                      if action.text() == MESH_EXPORT_FORMAT_STL)
    stl_action.trigger()
    wait_for_background()
    assert export_picker.call_args.kwargs["mesh_format"] == MESH_EXPORT_FORMAT_STL
    assert pv.read(output).n_cells > 12
    load_orca.assert_not_called()

    _select_fdm_workflow(window, FDM_GCODE_WORKFLOW)
    QTest.qWait(20)
    load_orca.assert_called_once()
    _select_fdm_workflow(window, FDM_MODEL_WORKFLOW)
    window.status_notifications.mark_read()


class FdmPrintingNavigationTest(unittest.TestCase):
    """Regression coverage for the FDM workspace."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_fdm_tab_sits_after_texture(self) -> None:
        """FDM must be a main tab beside Texture."""
        tab_ids = [tab_id for tab_id, _label in MAIN_TABS]
        self.assertEqual("texture", tab_ids[tab_ids.index("fdm") - 1])
        self.assertEqual("sla", tab_ids[tab_ids.index("fdm") + 1])
        self.assertEqual("FDM", dict(MAIN_TABS)["fdm"])
        self.assertEqual("SLA", dict(MAIN_TABS)["sla"])

    def test_printing_routes_are_registered(self) -> None:
        """The existing printing route must resolve to FDM."""
        self.assertEqual(["FDM"], SUB_TABS["fdm"])
        self.assertEqual(["SLA"], SUB_TABS["sla"])
        self.assertEqual("FDM", MODE_TITLES["FDM"])
        self.assertIn("FDM", PLACEHOLDER_MODES)
        self.assertIn("FDM", NON_GENERATIVE_MODES)

    def test_printing_main_tabs_open_directly_and_legacy_projects_restore(self):
        w = self.window
        bar = w.main_tab_bar
        for tab, mode in (("fdm", "FDM"), ("sla", "SLA")):
            index = next(i for i in range(bar.count()) if bar.tabData(i) == tab)
            bar.setCurrentIndex(index)
            assert (w.current_main_tab, w.current_mode) == (tab, mode)
            assert w.mode_navigation_frame.isHidden() == (mode == "SLA")
            assert w._project_navigation_target({"main_tab_id": "printing", "sub_tab_id": mode}) == (tab, mode)
        w.switch_main_tab("texture")
        assert not w.mode_navigation_frame.isHidden()
        w.feature_workbench.restore_route_keys(["printing:FDM", "printing:SLA"])
        assert w.feature_workbench.route_keys() == ["fdm:FDM", "sla:SLA"]

    def test_fdm_page_contains_detailed_printing_groups(self):
        from PySide6.QtWidgets import QLabel, QPushButton, QGroupBox

        w = self.window
        select_mode(w, "fdm", "FDM")
        page = w.stacked_widget.currentWidget()
        texts = (
            [x.text() for x in page.findChildren(QLabel)]
            + [x.text() for x in page.findChildren(QPushButton)]
            + [
                x.title().removeprefix("v  ").removeprefix(">  ")
                for x in page.findChildren(QGroupBox)
            ]
        )
        texts += [b.text() for b in w.fdm_actions_group.findChildren(QPushButton)]
        texts.append(w.printing_generate_button.text())
        for text in (
            "Import",
            "FDM Model",
            "Printing Parameters",
            "Nozzle Diameter",
            "Mesh Size",
            "Auto Mesh",
            "Export",
            "Stop",
        ):
            self.assertIn(text, texts)
        for text in (
            "Target Model",
            "Layer Slicing",
            "Mesh Settings",
            "Apply",
            "Export STL",
            "Solidify Layers",
            "Complete Solid",
            "Wall / Perimeter Count",
            "Infill",
            "Wall Lines",
            "Print Speed",
            "Temperature",
        ):
            self.assertNotIn(text, texts)

    def test_fdm_page_hides_generation_action_bar(self):
        w = self.window
        select_mode(w, "fdm", "FDM")
        self.assertTrue(w.sticky_actions_group.isHidden())
        select_mode(w, "lattice", "Normal")
        self.assertFalse(w.sticky_actions_group.isHidden())

    def test_fdm_page_keeps_upper_content_compact_above_actions(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication, QSizePolicy
        from source_behavior_fixtures import containing_layout

        w = self.window
        select_mode(w, "fdm", "FDM")
        page = w.stacked_widget.currentWidget()
        layout = page.widget().layout()
        self.assertEqual(
            QSizePolicy.Policy.Expanding, page.sizePolicy().verticalPolicy()
        )
        for key in ("title", "subtitle"):
            self.assertEqual(
                QSizePolicy.Policy.Fixed,
                w.page_meta["FDM"][key].sizePolicy().verticalPolicy(),
            )
        self.assertTrue(layout.itemAt(layout.count() - 1).spacerItem())
        meta = w.page_meta["FDM"]
        sections = meta["inspector_sections"]
        controls = (meta["title"], sections["parameters"])
        original_size = w.size()
        try:
            for width, height in ((1360, 880), (1120, 700)):
                with self.subTest(width=width, height=height):
                    w.resize(width, height)
                    QApplication.processEvents()
                    for widget in controls:
                        self.assertIsNotNone(containing_layout(layout, widget))
                        self.assertTrue(widget.isVisibleTo(page.widget()))
                    for above, below in zip(controls, controls[1:]):
                        bottom = above.mapTo(page.widget(), QPoint(0, above.height())).y()
                        top = below.mapTo(page.widget(), QPoint()).y()
                        self.assertLessEqual(bottom, top)
        finally:
            w.resize(original_size)
            QApplication.processEvents()
        self.assertGreaterEqual(w.mesh_command_slot.indexOf(w.fdm_actions_group), 0)

    def test_fdm_sticky_hide_does_not_force_old_blank_page_height(self):
        w = self.window
        select_mode(w, "fdm", "FDM")
        self.assertTrue(w.sticky_actions_group.isHidden())
        self.assertLess(
            w.stacked_widget.currentWidget().minimumHeight(), w.stacked_widget.height()
        )

    def test_fdm_actions_are_not_wrapped_in_inner_group(self):
        from PySide6.QtWidgets import QWidget, QGroupBox

        w = self.window
        select_mode(w, "fdm", "FDM")
        self.assertIs(type(w.fdm_actions_group), QWidget)
        self.assertEqual([], w.fdm_actions_group.findChildren(QGroupBox))

    def test_fdm_actions_match_sticky_button_row(self):
        from PySide6.QtWidgets import QHBoxLayout
        from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT

        w = self.window
        select_mode(w, "fdm", "FDM")
        layout = w.fdm_actions_group.layout()
        self.assertIsInstance(layout, QHBoxLayout)
        self.assertIs(w.printing_generate_button, w.sticky_generate_btn)
        self.assertTrue(w.printing_stop_button.isHidden())
        self.assertTrue(w.printing_export_stl_button.isHidden())
        self.assertIs(layout.itemAt(1).widget(), w.inputs["printing_fdm_mesh_size"])
        self.assertEqual(COMMAND_BUTTON_HEIGHT, w.printing_generate_button.height())
        auto = layout.itemAt(0).widget()
        field = layout.itemAt(1).widget()
        self.assertEqual(COMMAND_BUTTON_HEIGHT, auto.height())
        self.assertEqual(COMMAND_BUTTON_HEIGHT, field.height())
        self.assertTrue(auto.property("bottomCommandButton"))

    def test_fdm_import_uses_the_shared_header_trailing_slot(self):
        w = self.window
        select_mode(w, "fdm", "FDM")
        title = w.page_meta["FDM"]["title"]
        button = w.printing_import_button
        self.assertIs(title.parentWidget(), button.parentWidget())
        from source_behavior_fixtures import containing_layout

        layout = containing_layout(title.parentWidget().layout(), title)
        self.assertGreater(layout.indexOf(button), layout.indexOf(title))

    def test_fdm_import_button_loads_stl_on_build_plate(self):
        from unittest.mock import patch
        from xml.etree import ElementTree
        from zipfile import ZipFile

        import pyvista as pv
        from PySide6.QtTest import QTest

        from services.fdm_plate import OrcaBed, stage_fdm_plate

        w = self.window
        select_mode(w, "fdm", "FDM")
        _select_fdm_workflow(w, FDM_GCODE_WORKFLOW)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "specimen.STL"
            pv.Box(bounds=(0, 4, 0, 3, 0, 6)).triangulate().save(path)
            with (
                patch("ui_components.fdm_background_operations_mixin.get_open_file_name", return_value=str(path)) as picker,
                patch.object(w, "_show_error_popup") as error_popup,
            ):
                w.printing_import_button.click()
                self.assertIn("*.stl", picker.call_args.args[3])
                for _ in range(100):
                    if w.printing_import_button.isEnabled():
                        break
                    QTest.qWait(20)
                error_popup.assert_not_called()
            self.assertEqual("Model loaded for slicing: specimen.STL", w.status.text())
            self.assertAlmostEqual(72, w.current_mesh.volume)
            self.assertIsNone(w.current_model)
            self.assertIsNone(w.printing_gcode_source_path)

            controls = w.orca_slicer_controls
            self.assertEqual(len(controls.plate.positions), 1)
            bed = OrcaBed(((0, 0), (200, 0), (200, 200), (0, 200)), (), 200)
            controls.groups.set_bed("Test printer", bed)
            controls.plate.parts[0].setPos(24, -41)
            controls.plate._refresh()
            filament = SimpleNamespace(name=controls.filament.currentData())
            printer = SimpleNamespace(extension=".gcode", filaments=[filament])
            destination = path.with_suffix(".gcode")
            slicer_input = path.with_name("slicer-input.3mf")

            def run_slice(executable, printer, filament, destination, export, cancel, progress, *, placements,
                          enable_support=None):
                self.assertEqual((24, 41), (placements[0].x, placements[0].y))
                self.assertEqual(w.current_mesh.n_cells, stage_fdm_plate(slicer_input, placements, cancel))
                return destination

            with (
                patch.object(controls, "executable", path),
                patch.object(controls, "_printer", return_value=printer),
                patch.object(controls, "_choose_output_path", return_value=str(destination)),
                patch.object(controls, "_slice_finished") as finished,
                patch.object(w, "_show_error_popup") as error_popup,
                patch("services.orca_slicer.slice_with_orca", side_effect=run_slice),
            ):
                controls._slice()
                for _ in range(100):
                    if finished.called or error_popup.called:
                        break
                    QTest.qWait(20)
                error_popup.assert_not_called()
                finished.assert_called_once()
                with ZipFile(slicer_input) as package:
                    model_xml = ElementTree.fromstring(package.read("3D/3dmodel.model"))
                    item = model_xml.find("./{*}build/{*}item")
                    self.assertEqual([24, 41, 0], list(map(float, item.get("transform").split()[-3:])))
            controls.groups.clear()
        _select_fdm_workflow(w, FDM_MODEL_WORKFLOW)

    def test_transfer_sends_committed_model_to_fdm(self):
        from unittest.mock import patch

        w = self.window
        select_mode(w, "lattice", "Normal")
        model = _model()
        with patch.object(w, "current_model", model):
            w.send_current_model_to_3d_printing("FDM")
            self.assertEqual((w.current_main_tab, w.current_mode), ("fdm", "FDM"))
            self.assertIs(w.current_model, model)

    def test_fdm_receives_an_imported_surface(self):
        import pyvista as pv
        from unittest.mock import patch
        from PySide6.QtTest import QTest

        w = self.window
        select_mode(w, "lattice", "Normal")
        surface = pv.Box(bounds=(0, 4, 0, 3, 0, 6)).triangulate()
        with (patch.object(w, "current_model", None), patch.object(w, "current_mesh", surface)):
            w.send_current_model_to_3d_printing("FDM")
            for _ in range(100):
                if w.current_mode == "FDM":
                    break
                QTest.qWait(20)
            self.assertEqual((w.current_main_tab, w.current_mode), ("fdm", "FDM"), w.status.text())
            self.assertIs(w.current_mesh, surface)

    def test_fdm_page_replaces_active_solid_properties(self):
        from unittest.mock import patch

        w = self.window
        select_mode(w, "lattice", "Normal")
        with patch.object(w, "apply_render_settings"):
            w.feature_workbench.begin_solid("box")
            w.feature_workbench.apply_solid_properties(w.feature_workbench.pending_solid_spec)
        model = w.current_model
        self.assertTrue(w.stacked_widget.isHidden())
        w.send_current_model_to_3d_printing("FDM")
        self.assertEqual((w.current_main_tab, w.current_mode), ("fdm", "FDM"))
        self.assertFalse(w.stacked_widget.isHidden())
        self.assertTrue(w.feature_workbench.solid_properties.isHidden())
        self.assertIs(w.current_model, model)

    def test_fdm_apply_button_dispatches_printing_settings(self):

        from unittest.mock import patch
        w = self.window
        select_mode(w, "fdm", "FDM")
        for button, method in ((w.printing_generate_button, "apply_fdm_printing_settings"),
                               (w.sticky_output_btn, "save_current_surface_mesh"),
                               (w.printing_stop_button, "stop_fdm_printing_operation"),
                               (w.printing_import_button, "import_file_for_fdm")):
            if button in (w.printing_stop_button, w.printing_import_button):
                continue  # Their existing bound Qt callbacks are covered by the page tests.
            with patch.object(w, method) as callback:
                if button is w.sticky_output_btn:
                    next(a for a in button.menu().actions() if a.text() == "Surface").trigger()
                else:
                    button.click()
                callback.assert_called_once()

    def test_fdm_apply_creates_deposition_geometry(self) -> None:
        """FDM Apply must create deposition geometry while preserving the source geometry."""
        window = _FdmApplyWindow()
        original = window.current_model
        original_vertices = original.vertices.copy()

        self.assertTrue(window.apply_fdm_printing_settings())

        np.testing.assert_allclose(
            original_vertices, original.vertices, atol=1e-6
        )
        self.assertGreater(len(window.current_model.faces), len(original.faces))
        self.assertEqual(("FDM", False), window.render_call)
        self.assertFalse(window.current_model_is_visual_preview)
        self.assertIn("fdm_printing", window.current_model.profile)
        self.assertIn("fdm_layer_metrics", window.current_model.profile)
        profile = window.current_model.profile["fdm_printing"]
        self.assertEqual(0.4, profile["nozzle_diameter"])
        self.assertNotIn("wall_perimeter_count", profile)
        self.assertNotIn("infill_density", profile)
        self.assertNotIn("infill_pattern", profile)
        self.assertGreater(
            window.current_model.profile["fdm_layer_metrics"]["layer_count"], 0
        )
        self.assertGreater(
            window.current_model.profile["fdm_layer_metrics"]["path_count"], 0.0
        )
        self.assertIn("nozzle 0.4 mm", window.status_text)
        self.assertNotIn("walls", window.status_text)
        self.assertNotIn("infill", window.status_text)
        self.assertEqual(100, window.spinner.value)
        self.assertTrue(window.spinner.visible)

    def test_fdm_auto_mesh_overrides_manual_mesh_size(self) -> None:
        """FDM Auto Mesh must not keep using the stale manual mesh size."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(True)

        self.assertTrue(window.apply_fdm_printing_settings())

        profile = window.current_model.profile["fdm_printing"]
        self.assertNotEqual(0.5, profile["mesh_size"])
        self.assertAlmostEqual(
            (1.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0), profile["mesh_size"]
        )
        self.assertEqual(
            f"{profile['mesh_size']:.4g}",
            window.inputs["printing_fdm_mesh_size"].text(),
        )

    def test_fdm_stop_preserves_current_model(self) -> None:
        """FDM Stop must cancel work without clearing the current model."""
        window = _FdmApplyWindow()
        original = window.current_model

        window.stop_fdm_printing_operation()

        self.assertIs(original, window.current_model)
        self.assertFalse(window.clear_called)
        self.assertIn("FDM operation stopped", window.status_text)

    def test_fdm_apply_uses_newly_selected_workspace_model(self) -> None:
        from unittest.mock import patch

        window = _FdmApplyWindow()
        self.assertTrue(window.apply_fdm_printing_settings())
        latest = _FdmApplyWindow().current_model
        window.current_model = latest

        with patch("ui_components.fdm_background_operations_mixin.apply_fdm_surface_effect") as apply:
            window.apply_fdm_printing_settings()

        self.assertIs(apply.call_args.args[0], latest)

    def test_fdm_apply_respects_nozzle_diameter(self) -> None:
        """Changing nozzle diameter and applying again must update visible geometry."""
        window = _FdmApplyWindow()

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.2")
        window.apply_fdm_printing_settings()
        narrow_vertices = window.current_model.vertices.copy()
        narrow_path_count = window.current_model.profile["fdm_layer_metrics"]["path_count"]
        window = _FdmApplyWindow()

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.8")
        window.apply_fdm_printing_settings()

        self.assertNotEqual(narrow_vertices.shape, window.current_model.vertices.shape)
        self.assertLess(
            window.current_model.profile["fdm_layer_metrics"]["path_count"],
            narrow_path_count,
        )

    def test_gcode_import_auto_shows_solid_mesh_result(self) -> None:
        """Imported G-code must immediately generate the solid mesh path."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_layer_solid", window.current_model.profile)
        self.assertEqual(str(path), window.printing_gcode_source_path)
        self.assertIn("G-code layers solidified", window.status_text)
        self.assertEqual(("FDM", False), window.render_call)

    def test_gcode_import_auto_mesh_uses_imported_model_size(self) -> None:
        """G-code Auto Mesh must use imported path bounds before solidifying."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(True)
        fallback = (1.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        profile = window.current_model.profile["fdm_printing"]
        self.assertNotEqual(0.5, profile["mesh_size"])
        self.assertGreater(profile["mesh_size"], fallback)
        self.assertEqual(
            f"{profile['mesh_size']:.4g}",
            window.inputs["printing_fdm_mesh_size"].text(),
        )

    def test_fdm_auto_mesh_off_preserves_visible_manual_mesh_size(self) -> None:
        """Manual Mesh Size must stay visible when Auto Mesh is off."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(False)

        self.assertTrue(window.apply_fdm_printing_settings())

        self.assertEqual("0.5", window.inputs["printing_fdm_mesh_size"].text())

    def test_manual_mesh_size_changes_generated_surface_density(self) -> None:
        window = _FdmApplyWindow()
        mesh_size = window.inputs["printing_fdm_mesh_size"]

        mesh_size.setText("1.0")
        self.assertTrue(window.apply_fdm_printing_settings())
        coarse_faces = len(window.current_model.faces)
        window = _FdmApplyWindow()
        window.inputs["printing_fdm_mesh_size"].setText("0.2")
        self.assertTrue(window.apply_fdm_printing_settings())

        self.assertGreater(len(window.current_model.faces), coarse_faces)

    def test_gcode_apply_resolidifies_without_manual_button(self) -> None:
        """Apply must re-solidify imported G-code after removing the manual button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

            window.inputs["printing_fdm_mesh_size"] = _Text("2.0")

            self.assertTrue(window.apply_fdm_printing_settings())
        profile = window.current_model.profile["fdm_printing"]
        self.assertEqual(2.0, profile["mesh_size"])

    def test_gcode_import_updates_parameter_inputs_from_metadata(self) -> None:
        """Imported G-code metadata must update visible FDM parameter inputs."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertEqual("0.16", window.inputs["printing_fdm_layer_thickness"].text())
        self.assertEqual("0.6", window.inputs["printing_fdm_nozzle_diameter"].text())

    def test_gcode_metadata_locks_inputs_and_shows_override_button(self) -> None:
        """Metadata-supplied params must lock the input and reveal the Edit button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertTrue(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertTrue(window.inputs["printing_fdm_nozzle_diameter"].read_only)
        self.assertTrue(
            window.input_meta["printing_fdm_layer_thickness"]["override"].visible
        )
        self.assertTrue(
            window.input_meta["printing_fdm_nozzle_diameter"]["override"].visible
        )

    def test_override_button_reactivates_locked_input(self) -> None:
        """Clicking the Edit override must unlock the input and hide the button."""
        window = _FdmApplyWindow()
        window._set_fdm_field_locked("layer_thickness", True)

        window._on_fdm_override_clicked("layer_thickness")

        self.assertFalse(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertFalse(
            window.input_meta["printing_fdm_layer_thickness"]["override"].visible
        )
        self.assertTrue(window.inputs["printing_fdm_layer_thickness"].focused)

    def test_gcode_without_metadata_keeps_inputs_editable(self) -> None:
        """G-code lacking metadata must leave inputs editable with no override button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertFalse(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertFalse(
            window.input_meta["printing_fdm_nozzle_diameter"]["override"].visible
        )

    def test_gcode_solidify_sets_current_model_for_stl_export(self) -> None:
        """Solidified G-code layers must become the current STL-ready mesh."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_layer_solid", window.current_model.profile)
        self.assertIn("G-code layers solidified", window.status_text)

    def test_gcode_solidify_falls_back_to_visible_toolpath(self) -> None:
        """Solidify must show nozzle paths when strict closed contours are missing."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "open-path.gcode"
            path.write_text(_open_path_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_fdm", window.current_model.profile)
        self.assertIn("No closed contours found", window.status_text)


class _FdmApplyWindow(MainWindowModeStateMixin):
    def __init__(self) -> None:
        self.inputs = {
            "printing_fdm_layer_thickness": _Text("0.2"),
            "printing_fdm_nozzle_diameter": _Text("0.4"),
            "printing_fdm_mesh_size": _Text("0.5"),
        }
        self.mode_titles = {"FDM": "FDM", "Normal": "Normal"}
        self.status = SimpleNamespace(
            setText=lambda text: setattr(self, "status_text", text)
        )
        self.spinner = _Spinner()
        self.input_meta = {
            "printing_fdm_mesh_size": {"auto": _Toggle(False)},
            "printing_fdm_layer_thickness": {"override": _Button()},
            "printing_fdm_nozzle_diameter": {"override": _Button()},
        }
        self.current_model = _model()
        self.current_mesh = None
        self.current_model_is_visual_preview = False
        self.render_call = None
        self.clear_called = False

    def _printing_transfer_context(self):
        return id(self.current_model), id(self.current_mesh)

    def _render_current_model(self, mode: str, preview: bool) -> None:
        self.render_call = (mode, preview)

    def _start_background_task(
        self, _task_id, _status, task, on_success, on_failure, **_kwargs
    ) -> bool:
        """Run worker payloads immediately in this focused unit-test host."""
        try:
            on_success(task())
        except Exception as error:
            on_failure(str(error))
        return True

    def cancel_active_generation(self) -> bool:
        return False

    def stop_active_operations(self) -> bool:
        return self.cancel_active_generation()

    def clear_current_model(self) -> None:
        self.clear_called = True
        self.current_model = None


class _Toggle:
    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _Text:
    def __init__(self, text: str) -> None:
        self._text = text
        self.read_only = False
        self.focused = False

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text

    def setReadOnly(self, value: bool) -> None:
        self.read_only = value

    def setFocus(self) -> None:
        self.focused = True


class _Button:
    def __init__(self) -> None:
        self.visible = False

    def setVisible(self, value: bool) -> None:
        self.visible = value


class _Spinner:
    def __init__(self) -> None:
        self.value = None
        self.visible = False

    def setValue(self, value: int) -> None:
        self.value = value

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False


def _model() -> GeneratedModel:
    import pyvista as pv

    mesh = pv.Box(bounds=(0, 1, 0, 1, 0.05, 0.7)).triangulate()
    return GeneratedModel(
        vertices=mesh.points,
        faces=mesh.regular_faces,
        stats=MeshStats(0.0, 0.0, 0.0, 0.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="Test Model",
        description="Test",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


def _sample_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.5",
            "G1 X10 Y10",
            "G1 X10 Y10 Z0.4",
            "G1 X0 Y10 E1.0",
        ]
    )


def _metadata_gcode() -> str:
    return "\n".join(
        [
            "; layer_height = 0.16",
            "; nozzle_diameter = 0.6",
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.16",
            "G1 X10 Y0 E0.5",
        ]
    )


def _closed_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
            "G1 X0 Y0 E0.8",
        ]
    )


def _open_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
        ]
    )


def _open_path_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.5",
        ]
    )


if __name__ == "__main__":
    unittest.main()
