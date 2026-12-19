import pytest
from PySide6.QtCore import QPointF

from services.cad_sketch import Feature, apply_feature, volume
from ui_components import cad_sketch_dialog as editor


def test_loft_sections(qt_application, tmp_path, monkeypatch):
    d = editor.SketchEditor()
    d.operation.setCurrentIndex(3)
    d.add(-15, -15)
    d.add(15, 15)
    d.target.setCurrentIndex(1)
    d.tilt_u.setValue(12)
    d.add(-10, -10)
    d.add(10, 10)
    d.add_section()
    d.tilt_v.setValue(-15)
    d.end_profile.setCurrentIndex(1)
    d.add(2, 0)
    d.add(8, 0)
    d.target.setCurrentIndex(1)
    assert d.tilt_u.value() == 12 and d.depth.value() == 20
    assert d.commit(), d.hint.text()
    f = d.features[0]
    assert f.end_angles == (12, 0)
    assert f.sections[0].height == 40 and f.sections[0].tilt_v == -15
    part = str(tmp_path / "design.json")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: part)
    monkeypatch.setattr(editor, "get_open_file_name", lambda *args: part)
    d.save()
    d.undo()
    d.load()
    assert d.features == [f]
    d.edit_selected()
    d.target.setCurrentIndex(2)
    assert d.end_profile.currentData() == "Circle" and d.tilt_v.value() == -15
    d.remove_section()
    assert d.commit() and len(d.features[0].sections) == 0


def test_reusable_spline(qt_application, tmp_path, monkeypatch):
    d = editor.SketchEditor()
    d.operation.setCurrentIndex(6)
    for p in [(2, 2), (2, 22), (12, 37), (32, 47)]:
        d.add(*p)
    assert d.pad.curve[0] != d.pad.curve[-1]
    assert d.commit()
    assert d.bodies == [None]
    d.operation.setCurrentIndex(1)
    d.profile.setCurrentIndex(1)
    d.add(0, 0)
    d.add(2, 0)
    d.path_kind.setCurrentIndex(2)
    assert d.path_points == [(0, 20), (10, 35), (30, 45)]
    assert d.commit(), d.hint.text()
    assert d.features[-1].spline_path
    assert volume(d.bodies[-1]) > 600
    path = str(tmp_path / "curve.step")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: path)
    d.export()
    assert d.step_path == path, d.hint.text()


def test_snap_modes(qt_application):
    d = editor.SketchEditor()
    pad = d.pad
    pad.reference = [[(2.5, 3), (12.5, 3)]]
    pad.update_targets()
    pos = pad.origin()+QPointF(38, -14)
    assert pad.coordinates(pos) == (7.5, 3)
    assert pad.snap_label == "Midpoint"
    pad.snap_mode = "Grid"
    assert pad.coordinates(pos) == (8, 3)
    pad.snap_mode = "Off"
    assert pad.coordinates(pos) == (7.6, 2.8)


def test_inline_sketch_returns_to_studio(qt_application, monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QHBoxLayout, QWidget, QStackedWidget
    from modules.cad.pages import RegionStudioMixin

    window = QWidget()
    window.content_layout = QHBoxLayout(window)
    window.content_splitter = QWidget()
    window.content_layout.addWidget(window.content_splitter)
    window.feature_workbench = SimpleNamespace(command_bar=QWidget(window))
    window.stacked_widget = QStackedWidget(window)
    for _ in range(2):
        window.stacked_widget.addWidget(QWidget())
    window.page_index_by_mode = {"Region Studio": 0}
    studio = RegionStudioMixin()
    studio.app = window
    studio._open_sketch()
    assert not hasattr(window, "cad_sketch_editor")
    monkeypatch.setattr("constants.SKETCH_UI_ENABLED", True)
    studio._open_sketch()
    widget = window.cad_sketch_editor
    assert widget.window() is window and not widget.isWindow()
    assert window.content_splitter.isHidden()
    widget.add(4, 3)
    window.stacked_widget.setCurrentIndex(1)
    assert not window.content_splitter.isHidden() and widget.isHidden()
    window.stacked_widget.setCurrentIndex(0)
    studio._open_sketch()
    assert widget.profile_points == [(4, 3)]
    imported = []
    studio._region_studio_import = lambda sources: imported.extend(sources)
    widget.finished.emit("abc.step")
    assert imported == ["abc.step"] and widget.isHidden()
    window.close()
