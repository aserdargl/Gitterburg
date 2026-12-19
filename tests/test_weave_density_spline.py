"""Fixed-count coordinate distributions and live density editing."""
import json
import os

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_density import (checked_density, curve_values, default_density, density_axes,
                                redistribute, PERIODIC)
from core.weave_shape import METHODS
from core.weave_surfaces import SHAPES

SIZE, DIV = (60, 40, 80), (12, 10, 6)


def curve(method="PCHIP"):
    return dict(method=method, rows=[[0, 1], [30, 4], [70, .5], [100, 1]], enabled=True)


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("method", METHODS)
def test_distribution_keeps_original_graph(shape, method):
    cfg = dict(default_density(), curves={k: curve(method) for k in density_axes(shape)})
    args = shape, SIZE, DIV, "Woven"
    pts, edges, spans = network(*args)
    new, links, paths = network(*args, density=checked_density(cfg))
    assert not np.allclose(pts, new)
    assert edges == links and spans.keys() == paths.keys()
    assert len(np.unique(new.round(8), axis=0)) == len(pts)
    for key, path in paths.items():
        np.testing.assert_allclose(path[[0,-1]], new[list(key)], atol=1e-10)
    if shape == "Sphere":
        np.testing.assert_allclose(np.linalg.norm(new, axis=1), 30)
    for value in cfg["curves"].values():
        value["enabled"] = False
    np.testing.assert_array_equal(network(*args, density=cfg)[0], pts)


@pytest.mark.parametrize("axis", ["X", "Y", "Z"])
def test_cartesian_weight_direction(axis):
    args = "Box", SIZE, (20, 20, 20), "Grid"
    d = dict(default_density(), curves={axis: dict(method="Linear", rows=[[0,1],[100,6]], enabled=True)})
    pts = network(*args)[0]
    new = network(*args, density=d)[0]
    i = "XYZ".index(axis)
    np.testing.assert_allclose(np.delete(new,i,axis=1), np.delete(pts,i,axis=1))
    levels = np.unique(new[:,i].round(8))
    assert len(levels) == 21 and np.all(np.diff(np.diff(levels)) < 0)
    np.testing.assert_allclose(levels[[0,-1]], [-SIZE[i]/2, SIZE[i]/2])


@pytest.mark.parametrize("axis", PERIODIC)
@pytest.mark.parametrize("method", METHODS)
def test_periodic_distribution(axis, method):
    c = curve(method)
    v = curve_values(c, axis, np.array([0.,.0001,99.9999,100.]))
    assert v[0] == pytest.approx(v[-1])
    if method != "Linear":
        assert v[1]-v[0] == pytest.approx(v[-1]-v[-2], abs=1e-8)
    q = redistribute({"curves": {axis:c}},axis,np.linspace(0,1,61))
    assert q[0] == 0 and q[-1] == 1 and np.all(np.diff(q)>0)
    assert q[18] < .3
    c["rows"][-1][1] = 2
    with pytest.raises(ValueError):
        checked_density(dict(default_density(), curves={axis:c}))


def test_rings_and_bore():
    args = "Cylinder", SIZE, DIV, "Grid"
    d = dict(default_density(), curves={"R":curve()})
    for config in (dict(volume=True), dict(wall=False,caps=("Open","Grid"),cap_layout=[None,(16,6,12)])):
        pts, edges, _ = network(*args, **config)
        new, links, _ = network(*args, **config, density=d)
        before, after = [np.unique(np.linalg.norm(a[:,:2],axis=1).round(7)) for a in (pts,new)]
        assert links == edges and len(after) == len(before)
        assert after[0] == before[0] and after[-1] == before[-1]
        assert after[1] < before[1]


def test_latitude_and_regions():
    args = "Sphere", SIZE, DIV, "Grid"
    cfg = dict(default_density(), curves={"latitude":curve()})
    a = network(*args, density=cfg)[0]
    cfg["bands"].append([20,60,3,3,0,100,True])
    b = network(*args, density=cfg)[0]
    assert not np.allclose(a,b)
    np.testing.assert_allclose(a[a[:,0]<0],b[a[:,0]<0],atol=1e-10)
    np.testing.assert_allclose(np.linalg.norm(b,axis=1),30)
    cfg["curves"]["latitude"]["rows"][1][1] = float("nan")
    with pytest.raises(ValueError):
        checked_density(cfg)


def test_density_spline_editor(window):
    select_mode(window,"weave","Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    e.restore(None, [])
    e.workbench.choose("density")
    c = e.density_panel.spline
    assert c.key == "latitude" and c.position.value() == 0
    before = e.nodes.copy()
    c.factor.setValue(3)
    assert not np.allclose(before,e.nodes)
    c.axis.setCurrentIndex(c.axis.findData("theta"))
    c.select(0)
    c.factor.setValue(2)
    assert c.curve["rows"][-1][1] == 2
    c.axis.setCurrentIndex(0)
    c.undo.click()
    assert c.factor.value() == 1
    c.redo.click()
    assert c.factor.value() == 3
    c.enabled.click()
    assert not e.density["curves"]["latitude"]["enabled"]
    c.enabled.click()
    e.fields[0].setCurrentIndex(SHAPES.index("Cylinder"))
    e.fields[6].setValue(16)
    e.fields[5].setValue(18)
    e.workbench.choose("density")
    assert c.key == "Z" and c.plot.vertical
    e.workbench.splitter.setSizes([125,550])
    QTest.qWait(80)
    plot = c.plot
    c.snap.click()
    QTest.mousePress(plot,Qt.LeftButton,pos=plot.point(50,1).toPoint())
    QTest.mouseMove(plot,plot.point(60,1.6).toPoint())
    QTest.mouseRelease(plot,Qt.LeftButton,pos=plot.point(60,1.6).toPoint())
    assert c.position.value() == 60 and c.factor.value() == 1.6
    c.add.click()
    c.factor.setValue(4)
    c.method.setCurrentText("Linear")
    c.method.setCurrentText("PCHIP")
    result = e.nodes.copy()
    state = json.loads(json.dumps(e.snapshot()))
    c.reset.click()
    assert not np.allclose(e.nodes,result)
    warnings = []
    e.restore(state,warnings)
    assert not warnings
    np.testing.assert_allclose(e.nodes,result)
    e.workbench.set_active("density",False)
    assert not np.allclose(e.nodes,result)
    e.workbench.set_active("density",True)
    np.testing.assert_allclose(e.nodes,result)
    e.workbench.choose("density")
    c.select(2)
    QTest.qWait(100)
    if os.getenv("DENSITY_IMAGE"):
        path = os.environ["DENSITY_IMAGE"]
        window.grab().scaledToWidth(1160,Qt.SmoothTransformation).save(path)
        old = window.size()
        window.resize(window.minimumSize())
        QTest.qWait(100)
        e.density_panel.group.grab().save(path+".min.png")
        window.resize(old)
    c.remove.click()
    assert len(c.curve["rows"]) == 3
    e.fields[0].setCurrentIndex(SHAPES.index("Box"))
    c.axis.setCurrentIndex(c.axis.findData("X"))
    assert not c.plot.vertical

@pytest.mark.parametrize("shape", ["Cylinder", "Sphere", "Hyperboloid", "Torus"])
def test_azimuth_only(shape):
    d = dict(default_density(), curves={"theta": curve()})
    args = shape, SIZE, DIV, "Woven"
    pts, _, _ = network(*args)
    new, _, _ = network(*args, density=d)
    np.testing.assert_allclose(new[:,2], pts[:,2])
    np.testing.assert_allclose(np.linalg.norm(new[:,:2],axis=1), np.linalg.norm(pts[:,:2],axis=1))
    assert not np.allclose(new,pts)
    angles = np.arctan2(new[:,1],new[:,0])
    assert len(np.unique(angles.round(7))) == DIV[0]
