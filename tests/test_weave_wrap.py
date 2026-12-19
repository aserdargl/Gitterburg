"""Regression coverage for sleeves, scan envelopes and feature editing."""
import json
import os
import numpy as np
import pytest
import trimesh
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401
from core.weave import network
from core.weave_wrap import scan_sections, checked
from services.weave_solid import SolidSettings, build_weave_solid


def sleeve(**kw):
    return network("Wrap", (24, 18, 32), (12, 8, 2), "Woven", wrap=kw)


def test_sleeve_seam_and_frame():
    p, edges, _ = sleeve(start=0, sweep=180, upper=180, offset=2)
    assert len(p) == 13*9 and p[:,1].min() >= -1e-10
    assert p[:,0].max() == 14 and p[:,1].max() == 11
    assert len(sleeve(sweep=360, upper=360)[0]) == 12*9
    partial, _, _ = sleeve(sweep=360, upper=250, straps=True)
    assert len(np.unique(partial.round(7), axis=0)) == len(partial)
    q, links, spans = sleeve(cut=True, height=35, rim=True, rails=True, straps=True, length=8, rise=4)
    assert len(q) < len(p)+8 and len(links) > len(edges)
    assert set(range(len(q))) == {i for edge in links for i in edge}
    paths = [spans.get(key,q[list(key)]) for key in links]
    model = build_weave_solid(paths, SolidSettings())
    mesh = trimesh.Trimesh(model.vertices, model.faces, process=False)
    assert mesh.is_watertight and mesh.body_count == 1


@pytest.mark.parametrize("ext", ["stl","obj"])
def test_scan_envelope(tmp_path, ext):
    file = tmp_path / ("arm."+ext)
    mesh = trimesh.creation.cylinder(12, 32, sections=128)
    mesh.apply_translation([12,7,3])
    mesh.export(file)
    size, rows = scan_sections(file)
    np.testing.assert_allclose(size, [24,24,32])
    pts, _, _ = sleeve(scan_on=True, scan=rows, offset=3)
    np.testing.assert_allclose(np.linalg.norm(pts[:,:2],axis=1), 15, atol=.001)
    with pytest.raises(ValueError):
        checked({"scan": rows[:4]})


def test_forearm_template(window, tmp_path, monkeypatch):
    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    w.choose("network")
    base = e.nodes.copy()
    w.choose("wrap")
    e.wrap.preset()
    assert e.shape == "Wrap" and e.wrap.data["straps"] and e.options["lift"] == 6
    QTest.qWait(120)
    if os.getenv("WRAP_IMAGE"):
        window.grab().save(os.environ["WRAP_IMAGE"])
    assert not w.scroll.horizontalScrollBar().maximum()
    w.commit()
    original = e.nodes.copy()
    w.choose("network")
    np.testing.assert_allclose(e.nodes, base)
    assert not w.items["wrap"].isHidden()
    w.commit()
    np.testing.assert_allclose(original, e.nodes)
    w.choose("cut")
    e.wrap.controls["cut"].click()
    assert len(e.nodes) < len(original)
    w.revert()
    np.testing.assert_allclose(original, e.nodes)
    w.choose("wrap")
    sleeve = e.nodes.copy()
    assert len(sleeve) == len(original) - 8
    e.history.append(((0,1), 2))
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.history == [((0,1), 2)]
    np.testing.assert_allclose(sleeve, e.nodes)
    w.commit()
    np.testing.assert_allclose(original, e.nodes)
    w.set_active("straps", False)
    assert len(e.nodes) == len(original)-8
    w.set_active("straps", True)
    np.testing.assert_allclose(original, e.nodes)

    file = tmp_path / "scan.stl"
    trimesh.creation.cylinder(20, 110, sections=128).export(file)
    monkeypatch.setattr("ui_components.weave_wrap_panel.get_open_file_name", lambda *a, **kw: str(file))
    e.wrap.load()
    assert e.wrap.data["scan_on"] and not e.fields[2].isEnabled()
    scan = e.nodes.copy()
    file.unlink()
    e.restore(json.loads(json.dumps(e.snapshot())), warnings)
    assert not warnings
    np.testing.assert_allclose(scan, e.nodes)
    w.choose("network")
    np.testing.assert_allclose(e.nodes, base)
    e.fields[5].setValue(15)
    e.restore(json.loads(json.dumps(e.snapshot())), warnings)
    assert not warnings and e.shape != "Wrap"
    w.commit()
    assert e.shape == "Wrap" and e.network_args[2][0] == 15
