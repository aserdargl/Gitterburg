from __future__ import annotations

from zipfile import ZipFile

import numpy as np
import pytest

from services.fdm_toolpath_preview import INFILL, SUPPORT, WALLS, load_toolpath_preview
from services.task_cancellation import TaskCancelledError
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def _write_slice(path, packed):
    layer, z, role = ("CHANGE_LAYER", "Z_HEIGHT", "FEATURE") if packed else ("LAYER_CHANGE", "Z", "TYPE")
    content = f"""G90
M83
G1 X95 Y95 Z0.3
G1 X150 Y95 E1
;{layer}
;{z}:0.2
;{role}:Outer wall
G1 X0 Y0 Z0.8
G1 Z0.2
G1 X10 E1
G1 X25 Y25
;{role}:Sparse infill
G1 X4 Y4
G1 X5 Y5 E1
;{layer}
;{z}:0.35
;{role}:Support
G1 X3 Y7 Z0.35
G1 X6 Y7 E1
;{role}:Custom
G1 X100 E1
"""
    if packed:
        with ZipFile(path, "w") as package:
            package.writestr("Metadata/plate_1.gcode", content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


@pytest.mark.parametrize("packed", [False, True])
def test_orca_layers_use_printed_moves_and_the_reported_z(tmp_path, packed):
    suffix = ".gcode.3mf" if packed else ".gcode"
    path = _write_slice(tmp_path / f"part{suffix}", packed)
    preview = load_toolpath_preview(path)
    assert [layer.height for layer in preview.layers] == [0.2, 0.35]
    assert preview.bounds == (0.0, 0.0, 10.0, 7.0)
    assert np.array_equal(preview.layers[0].paths[WALLS], [[0, 0, 10, 0]])
    assert np.array_equal(preview.layers[0].paths[INFILL], [[4, 4, 5, 5]])
    assert np.array_equal(preview.layers[1].paths[SUPPORT], [[3, 7, 6, 7]])


def test_markerless_preview_follows_extrusion_z_and_is_cancellable(tmp_path):
    path = tmp_path / "part.gcode"
    path.write_text("M83\nG1 Z0.2\nG1 X2 E1\nG1 Z2\nG1 X4\nG1 Z0.45\nG1 X6 E1\n",
                    encoding="utf-8")
    assert [layer.height for layer in load_toolpath_preview(path).layers] == [0.2, 0.45]
    with pytest.raises(TaskCancelledError):
        load_toolpath_preview(path, lambda: True)


def test_fdm_shows_sliced_layers_and_restores_geometry_on_navigation(window, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from modules.printing.catalog import FDM_GCODE_WORKFLOW, FDM_MODEL_WORKFLOW

    def select_workflow(workflow):
        tabs = window.sub_tab_bar
        tabs.setCurrentIndex(next(index for index in range(tabs.count()) if tabs.tabData(index) == workflow))

    path = _write_slice(tmp_path / "part.gcode", False)
    monkeypatch.setattr("ui_components.orca_slicer_controls.show_export_notification", lambda *_: None)
    monkeypatch.setattr("services.orca_slicer.find_orca_executable", lambda *_: None)
    select_mode(window, "fdm", "FDM")
    select_workflow(FDM_GCODE_WORKFLOW)
    slicer = window.orca_slicer_controls
    slicer._slice_finished(path, slicer._preview_context())
    for _ in range(100):
        if slicer.layer_button.isChecked():
            break
        QTest.qWait(20)

    preview = slicer.layer_preview
    assert preview is not None, window.status.text()
    assert window.right_preview_stack.currentWidget() is preview
    assert window.view_group.isVisible() and not window.view_group.isEnabled()
    assert window.display_group.isVisible() and not window.display_group.isEnabled()
    assert window.status_message_button.isVisible() and window.status_message_button.isEnabled()
    assert window.sound_button.isVisible() and window.sound_button.isEnabled()
    assert preview.slider.minimum() == 1 and preview.slider.maximum() == 2
    assert preview.canvas.layer.height == 0.2
    preview.slider.setValue(2)
    assert preview.canvas.layer.height == 0.35
    assert "2 / 2" in preview.position.text()
    assert preview.legend[SUPPORT].isVisible() and preview.legend[WALLS].isHidden()

    preview.view_3d.click()
    stack = preview.stack_canvas
    assert preview.views.currentWidget() is stack and preview.slider.value() == 2
    assert preview.legend[SUPPORT].isVisible() and preview.legend[WALLS].isVisible()
    assert stack.visible_layer == stack._web_camera()["toolpaths"]["layer"] == 1
    preview.slider.setValue(1)
    assert stack.visible_layer == stack._web_camera()["toolpaths"]["layer"] == 0
    assert preview.legend[SUPPORT].isHidden() and preview.legend[WALLS].isVisible()

    azimuth = stack.azimuth
    center = stack.rect().center()
    QTest.mousePress(stack, Qt.MouseButton.LeftButton, pos=center)
    QTest.mouseMove(stack, center + QPoint(40, 10))
    QTest.mouseRelease(stack, Qt.MouseButton.LeftButton, pos=center + QPoint(40, 10))
    assert stack.azimuth != azimuth
    QTest.mouseDClick(stack, Qt.MouseButton.LeftButton, pos=center)
    assert stack.azimuth == azimuth
    preview.slider.setValue(2)
    preview.view_3d.click()
    assert preview.views.currentWidget() is preview.canvas and preview.slider.value() == 2
    assert preview.legend[SUPPORT].isVisible() and preview.legend[WALLS].isHidden()

    slicer.layer_button.click()
    assert window.right_preview_stack.currentWidget() is slicer.plate
    plate = slicer.plate
    assert plate.orbit.isVisible()
    assert window.view_group.isEnabled() and window.view_cube.isEnabled()
    window.view_buttons["Top"].click()
    assert abs(plate.orbit.camera_axes()[2][2] - 1) < 1e-6
    window.view_cube.orientation_selected.emit((1, 0, 0))
    assert plate.orbit.isVisible()
    assert abs(plate.orbit.camera_axes()[2][0] - 1) < 1e-6
    _, up, _ = plate.orbit.camera_axes()
    window.view_rotate_plus_btn.click()
    assert abs(up @ plate.orbit.camera_axes()[1]) < 1e-6
    slicer.show_model()
    assert window.right_preview_stack.currentWidget() is window.geometry_preview_panel
    slicer.layer_button.click()
    assert window.right_preview_stack.currentWidget() is preview
    select_workflow(FDM_MODEL_WORKFLOW)
    assert window.right_preview_stack.currentWidget() is window.geometry_preview_panel
    select_workflow(FDM_GCODE_WORKFLOW)
    assert window.right_preview_stack.currentWidget() is preview
    select_mode(window, "lattice", "Normal")
    QTest.qWait(50)
    assert window.right_preview_stack.currentWidget() is window.geometry_preview_panel
    assert window.view_group.isVisible() and window.view_group.isEnabled()
    assert window.display_group.isEnabled()
    select_mode(window, "fdm", "FDM")
    QTest.qWait(50)
    assert window.right_preview_stack.currentWidget() is preview
    assert preview.slider.value() == 2
    context = slicer._preview_context()
    slicer.reset_layer_preview()
    assert window.right_preview_stack.currentWidget() is slicer.plate
    assert preview.data is None and not slicer.layer_button.isEnabled()
    slicer._slice_finished(path, context)
    assert not slicer.layer_button.isEnabled()
