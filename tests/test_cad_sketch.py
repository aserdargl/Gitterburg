from math import pi

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from services.cad_sketch import Feature, apply_feature, volume
from ui_components import cad_sketch_dialog as editor


@pytest.mark.parametrize("plane", ["XY", "XZ", "YZ"])
def test_cut_and_join(plane):
    box = Feature("Rectangle", [(-10, -10), (10, 10)], plane=plane, depth=-8)
    body = apply_feature(None, box)
    hole = Feature("Circle", [(0, 0), (3, 0)], plane=plane, depth=-10, cut=True)
    drilled = apply_feature(body, hole)
    assert volume(drilled) == pytest.approx((400-9*pi)*8)
    boss = Feature("Circle", [(0, 0), (4, 0)], plane=plane, depth=5)
    assert volume(apply_feature(drilled, boss)) == pytest.approx(volume(drilled)+80*pi)


def test_revolve_and_sweep():
    half = Feature("Rectangle", [(2, 0), (5, 7)], "Revolve", angle=180)
    assert volume(apply_feature(None, half)) == pytest.approx(pi*(25-4)*7/2)
    pipe = Feature("Circle", [(3, 8), (6, 8)], "Sweep", path=[(0, 30), (20, 30)])
    assert volume(apply_feature(None, pipe)) == pytest.approx(pi*9*50)
    triangle = Feature("Polygon", [(0, 0), (10, 0), (0, 5)], depth=8)
    assert volume(apply_feature(None, triangle)) == pytest.approx(200)


@pytest.mark.parametrize("feature", [
    Feature("Circle", [(0, 0), (0, 0)]),
    Feature("Rectangle", [(0, 0), (2, 1)], depth=0),
    Feature("Rectangle", [(-1, 0), (2, 1)], "Revolve"),
    Feature("Polygon", [(0, 0), (3, 3), (0, 3), (3, 0)]),
    Feature("Circle", [(0, 0), (3, 0)], "Sweep", path=[(1, 10)]),
    Feature("Circle", [(0, 0), (3, 0)], cut=True),
])
def test_invalid_features(feature):
    with pytest.raises(ValueError):
        apply_feature(None, feature)


def test_design_and_region_round_trip(qt_application, tmp_path, monkeypatch):
    from services.region_project_mesh import create_project_from_stl_paths
    from services.import_preview_mesh import load_region_import_preview

    dialog = editor.SketchDialog()
    dialog.show()
    qt_application.processEvents()
    origin = dialog.pad.origin().toPoint()
    for offset in (QPoint(-50, -50), QPoint(50, 50)):
        QTest.mouseClick(dialog.pad, Qt.LeftButton, pos=origin+offset)
    assert dialog.commit(), dialog.hint.text()
    dialog.profile.setCurrentIndex(1)
    dialog.mode.setCurrentIndex(1)
    dialog.add(0, 0)
    dialog.add(3, 0)
    assert dialog.preview()
    assert len(dialog.features) == 1
    design = str(tmp_path / "part.json")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: design)
    dialog.save()
    assert len(dialog.features) == 2
    dialog.edit_selected()
    assert dialog.profile_points == [(0, 0), (3, 0)]
    assert len(dialog.pad.reference) == 12
    dialog.history.setCurrentRow(0)
    dialog.edit_selected()
    dialog.depth.setValue(10)
    assert dialog.commit()
    assert volume(dialog.bodies[-1]) == pytest.approx((400-9*pi)*10)
    dialog.undo()
    assert len(dialog.features) == 1 and not dialog.profile_points
    monkeypatch.setattr(editor, "get_open_file_name", lambda *args: design)
    dialog.load()
    assert volume(dialog.bodies[-1]) == pytest.approx((400-9*pi)*20)
    path = str(tmp_path / "part.step")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: path)
    dialog.export()
    assert dialog.step_path == path, dialog.hint.text()
    project = create_project_from_stl_paths([path])
    assert len(project.regions) == 1
    assert load_region_import_preview(project.regions).mesh.n_cells > 12


def test_sweep_sketch(qt_application):
    dialog = editor.SketchDialog()
    dialog.operation.setCurrentIndex(1)
    dialog.add(-2, -2)
    dialog.add(2, 2)
    dialog.target.setCurrentIndex(1)
    dialog.add(0, 30)
    dialog.add(20, 30)
    assert dialog.commit(), dialog.hint.text()
    assert volume(dialog.bodies[-1]) == pytest.approx(800)
    dialog.edit_selected()
    dialog.target.setCurrentIndex(1)
    assert dialog.pad.points == [(0, 30), (20, 30)]
    dialog.close()
