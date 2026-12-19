from math import pi

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from services.cad_constraints import solve
from services.cad_detail import sharp_edges
from services.cad_sketch import Feature, apply_feature, volume
from ui_components import cad_sketch_dialog as editor

BOX = [(-10, -10), (10, 10)]
CURVE = [(-6, 0), (0, 6), (6, 0), (0, -6)]


@pytest.mark.parametrize("plane", ["XY", "YZ", "XZ"])
@pytest.mark.parametrize("depth", [-20, 20])
def test_loft(plane, depth):
    loft = Feature("Rectangle", BOX, "Loft", plane, depth=depth, end_points=[(-5, -5), (5, 5)])
    assert volume(apply_feature(None, loft)) == pytest.approx((400+200+100)*20/3)


@pytest.mark.parametrize("kind,loss", [("Fillet", 4-pi), ("Chamfer", 2)])
def test_dressing(kind, loss):
    body = apply_feature(None, Feature("Rectangle", BOX))
    detail = Feature("Rectangle", (), kind, edges=[1], size=2)
    assert volume(apply_feature(body, detail)) == pytest.approx(8000-loss*20)
    with pytest.raises(ValueError):
        apply_feature(body, Feature("Rectangle", (), kind, edges=[99]))
    with pytest.raises(ValueError):
        apply_feature(None, detail)
    with pytest.raises(ValueError):
        apply_feature(body, Feature("Rectangle", (), kind, edges=[1], edge_count=30))


def test_cylinder_seam():
    body = apply_feature(None, Feature("Circle", [(0, 0), (8, 0)]))
    edges = list(dict(sharp_edges(body)))
    assert len(edges) == 2
    assert volume(apply_feature(body, Feature("Rectangle", (), "Fillet", edges=edges))) < volume(body)


def test_constraint_system():
    fixed = ("Fixed", 0, 0, 1, 2)
    rules = [fixed, ("Horizontal", 0, 1, 0, 0), ("Distance", 0, 1, 5, 0),
             ("Vertical", 1, 2, 0, 0), ("Delta Y", 1, 2, -10, 0)]
    assert solve([(1, 2), (4, 4), (8, -7)], rules) == ((1, 2), (6, 2), (6, -8))
    with pytest.raises(ValueError, match="Conflicting"):
        solve([(1, 2), (2, 3)], [fixed, ("Fixed", 1, 1, 2, 3), ("Horizontal", 0, 1, 0, 0)])


def test_constraint_edit(qt_application):
    d = editor.SketchDialog()
    d.profile.setCurrentIndex(2)
    for x, y in [(0, 0), (10, 0), (10, 10)]:
        d.add(x, y)
    bar = d.constraints
    bar.kind.setCurrentIndex(1)
    bar.add()
    d.xy[0][1].setValue(15)
    d.replace()
    assert d.profile_points == [(0, 0), (15, 0), (15, 10)]
    bar.kind.setCurrentIndex(3)
    bar.value.setValue(4)
    bar.add()
    assert len(d.rules) == 1
    assert "Conflicting" in d.hint.text()
    d.delete_point(0)
    assert d.rules[0][1:3] == (0, 1)
    d.delete_point(0)
    assert not d.rules
    d.close()


def test_loft_spline_selection_and_reload(qt_application, tmp_path, monkeypatch):
    d = editor.SketchDialog()
    d.show()
    d.operation.setCurrentIndex(3)
    for p in BOX:
        d.add(*p)
    d.target.setCurrentIndex(1)
    d.end_profile.setCurrentIndex(3)
    for p in CURVE:
        d.add(*p)
    assert len(d.pad.curve) > 10
    d.constraints.a.setValue(1)
    d.constraints.b.setValue(3)
    d.constraints.add()
    assert d.commit(), d.hint.text()
    d.operation.setCurrentIndex(4)
    qt_application.processEvents()
    x, y = d.view.screen_edges[1].mean(0)
    QTest.mouseClick(d.view, Qt.LeftButton, pos=QPoint(round(x), round(y)))
    assert d.edges == {1}
    assert d.preview(), d.hint.text()
    assert d.commit(), d.hint.text()
    result = volume(d.bodies[-1])
    assert result < volume(d.bodies[0])
    filename = str(tmp_path / "solid.json")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: filename)
    d.save()
    d.undo()
    monkeypatch.setattr(editor, "get_open_file_name", lambda *args: filename)
    d.load()
    assert len(d.features) == 2, d.hint.text()
    assert d.features[0].end_rules == (("Horizontal", 0, 2, 0, 0),)
    assert volume(d.bodies[-1]) == pytest.approx(result)
    d.edit_selected()
    assert d.edges == {1}
    d.edge_bar.size_box.setValue(.5)
    assert d.commit(), d.hint.text()
    assert volume(d.bodies[-1]) > result
    path = str(tmp_path / "loft.step")
    monkeypatch.setattr(editor, "get_save_file_name", lambda *args: path)
    d.export()
    assert d.step_path == path, d.hint.text()
    d.close()


@pytest.mark.parametrize("kind", ["Parallel", "Perpendicular", "Equal length"])
def test_two_segment_relations(kind):
    import numpy as np
    from services.cad_constraints import without_point

    rules = [(kind, 0, 1, 2, 3)]
    points = [(0, 0), (10, 0), (10, 12), (2, 8)]
    a, b, c, d = np.array(solve(points, rules))
    u, v = b-a, d-c
    if kind == "Parallel":
        assert u[0]*v[1] == pytest.approx(u[1]*v[0], abs=1e-6)
    elif kind == "Perpendicular":
        assert abs(u @ v) < 1e-6
    else:
        assert np.linalg.norm(u) == pytest.approx(np.linalg.norm(v))
    assert not list(without_point(rules, 3))
    assert list(without_point([(kind, 1, 2, 3, 4)], 0)) == rules
