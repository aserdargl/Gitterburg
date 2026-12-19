"""Real Qt navigation and project round trips for the Weave inspector."""
import json
import os

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_weave_inspector(window):
    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    editor = window.weave_editor
    work = editor.workbench
    editor.restore(None, [])
    QTest.qWait(100)
    assert work.ribbon.isVisible()
    assert work.current is None and not editor.features and work.root.isHidden()
    assert work.properties_panel.isHidden() and not editor.view.projected_paths
    empty = json.loads(json.dumps(editor.snapshot()))
    QTest.mouseClick(editor.view, Qt.LeftButton, pos=editor.view.rect().center())
    assert not editor.selected and editor.active_path is None
    work.buttons["body"].click()
    assert editor.body.showing() and "network" not in editor.features
    work.cancel.click()
    assert work.current is None and work.properties_panel.isHidden()
    assert "solid" in work.buttons and "solid" in work.items
    work.buttons["body"].click()
    assert work.current == "body" and editor.body.group.isVisible()
    editor.body.shape.setCurrentIndex(1)
    editor.body.diameter.setValue(48)
    editor.body.height.setValue(64)
    assert editor.body.showing() and "network" not in editor.features
    work.buttons["network"].click()
    assert not editor.body.showing() and "network" in editor.features
    assert editor.edges and editor.shape == "Cylinder"
    np.testing.assert_allclose(np.ptp(editor.nodes, axis=0), [48, 48, 64])
    editor.restore(empty, [])
    assert work.current is None and not editor.features
    work.buttons["network"].click()
    assert work.current == "network" and editor.grid.isVisible()
    assert window.mode_navigation_frame.isHidden()
    assert len(work.buttons) == 13 and len(work.actions) == 18
    for button in work.buttons.values():
        assert button.isVisible()
        assert 40 <= button.height() <= 54 and button.width() >= 44
        assert button.toolButtonStyle() == Qt.ToolButtonTextUnderIcon
        assert not button.icon().isNull() and button.text() and button.accessibleName()
    for button in (work.add, work.remove, work.cancel, work.apply):
        assert button.height() == window.sticky_output_btn.height()
    assert not work.buttons["surfaces"].isEnabled()
    editor.fields[0].setCurrentIndex(7)
    editor.fields[5].setValue(20)
    editor.fields[6].setValue(16)
    work.apply.click()
    original = editor.nodes.copy()
    work.buttons["density"].click()
    editor.density_panel.add.click()
    work.cancel.click()
    assert work.current == "network" and "density" not in editor.features
    np.testing.assert_allclose(editor.nodes, original)
    work.buttons["density"].click()
    editor.density_panel.add.click()
    work.apply.click()
    changed = editor.nodes.copy()
    assert not np.allclose(changed, original)
    work.items["density"].setCheckState(0, Qt.Unchecked)
    np.testing.assert_allclose(editor.nodes, original)
    state = json.loads(json.dumps(editor.snapshot()))
    warnings = []
    editor.restore(state, warnings)
    assert not warnings and work.current == "density"
    assert not editor.density_panel.group.isEnabled()
    work.items["density"].setCheckState(0, Qt.Checked)
    np.testing.assert_allclose(editor.nodes, changed)
    work.remove.click()
    assert work.items["density"].isHidden()
    np.testing.assert_allclose(editor.nodes, original)
    work.buttons["density"].click()
    np.testing.assert_allclose(editor.nodes, changed)
    work.buttons["network"].click()
    patterns = editor.fields[1]
    assert [patterns.itemText(i) for i in range(patterns.count())].count("\u00dcstten/alttan") == 1
    assert patterns.findText("Alttan/\u00fcstten") == -1
    patterns.setCurrentIndex(patterns.findData("Reverse Woven"))
    assert editor.network_args[-1] == "Reverse Woven"
    legacy = json.loads(json.dumps(editor.snapshot()))
    legacy["workbench"]["features"].append("solid")
    legacy["workbench"]["current"] = "solid"
    editor.restore(legacy, warnings)
    assert not warnings and work.current == "solid" and "solid" in editor.features
    assert editor.network_args[-1] == "Reverse Woven"
    assert editor.solid.group.isVisible()
    assert editor.fields[1].currentText() == "\u00dcstten/alttan"
    QTest.qWait(120)
    if os.getenv("WEAVE_WORKBENCH_IMAGE"):
        window.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"])
    for key, action in work.actions.items():
        if key == "sketch":
            assert not action.isEnabled()
            action.trigger()
            assert work.current != key
            continue
        assert action.isEnabled()
        action.trigger()
        assert work.current == key
        assert [k for k, p in work.panels.items() if p.isVisible()] == [key]
        assert work.sections[key].isVisible()
        assert not work.scroll.horizontalScrollBar().maximum()
    work.splitter.setSizes([144, 500])
    work.save_split()
    sizes = work.splitter.sizes()
    work.splitter.setSizes([240, 400])
    assert work.splitter.restoreState(work.settings.value("splitter"))
    assert work.splitter.sizes() == sizes
    select_mode(window, "lattice", "Normal")
    assert not work.ribbon.isVisible()
    select_mode(window, "weave", "Weave")
    assert work.ribbon.isVisible() and work.current == "links"


def test_weave_tree_context_actions(window):
    select_mode(window, "weave", "Weave")
    editor = window.weave_editor
    editor.restore(None, [])
    work = editor.workbench
    work.choose("density")
    work.choose("network")
    QTest.qWait(30)
    sizes = work.splitter.sizes()
    work.apply.click()
    QTest.qWait(30)
    assert work.properties_panel.isHidden()

    def open_menu(item):
        work.tree.scrollToItem(item)
        pos = work.tree.visualItemRect(item).center()
        QTest.mouseClick(work.tree.viewport(), Qt.RightButton, pos=pos)
        viewport = work.tree.viewport()
        event = QContextMenuEvent(QContextMenuEvent.Mouse, pos, viewport.mapToGlobal(pos))
        QApplication.sendEvent(viewport, event)
        assert work.tree_menu.isVisible()

    open_menu(work.items["network"])
    assert not work.delete_action.isEnabled()
    work.tree_menu.close()
    open_menu(work.items["density"])
    assert work.properties_panel.isHidden()
    assert work.delete_action.isEnabled()
    if os.getenv("WEAVE_WORKBENCH_IMAGE"):
        work.tree_menu.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"] + ".menu.png")
    QTest.mouseClick(work.tree_menu, Qt.LeftButton, pos=work.tree_menu.actionGeometry(work.edit_action).center())
    QTest.qWait(30)
    assert work.current == "density" and work.properties_panel.isVisible()
    assert work.splitter.sizes() == sizes
    work.apply.click()
    QTest.qWait(30)
    open_menu(work.items["density"])
    QTest.mouseClick(work.tree_menu, Qt.LeftButton, pos=work.tree_menu.actionGeometry(work.delete_action).center())
    assert work.properties_panel.isHidden()
    assert work.items["density"].isHidden() and "density" not in editor.features

def test_weave_compact_ribbon(window):
    select_mode(window, "weave", "Weave")
    work = window.weave_editor.workbench
    size, language = window.size(), window.current_language
    try:
        window.resize(window.minimumSize())
        for lang in ("TR", "EN"):
            window.current_language = lang
            window.apply_language()
            QTest.qWait(100)
            assert window.mode_navigation_frame.isHidden()
            if os.getenv("WEAVE_WORKBENCH_IMAGE"):
                work.ribbon.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"]+"."+lang+".png")
            assert len({b.y() for b in work.buttons.values()}) == 1
            assert len({b.width() for b in work.buttons.values()}) == 1
            e = work.editor
            for controls in ((e.add, e.remove, e.undo, e.cancel, e.fit),
                             (e.solid.geometry, e.solid.show, e.solid.generate, e.solid.pull),
                             (e.density_panel.spline.add, e.density_panel.spline.remove,
                              e.density_panel.spline.undo, e.density_panel.spline.redo,
                              e.density_panel.spline.reset, e.density_panel.spline.fit)):
                assert len({b.parentWidget() for b in controls}) == 1
            for group in (work.buttons.values(), work.commands):
                assert len({b.height() for b in group}) == 1
                assert all(not b.font().bold() for b in group)
                assert all(b.fontMetrics().horizontalAdvance(b.text()) <= b.width()-4 for b in group)
            for key, button in work.buttons.items():
                assert work.ribbon.rect().contains(button.geometry()), key
                assert button.fontMetrics().horizontalAdvance(button.text()) <= button.width()-4, key
        window.switch_main_tab("tpms")
        assert work.ribbon.isHidden() and window.tpms_features.ribbon.isVisible()
        assert window.mode_navigation_frame.isHidden()
        window.switch_main_tab("texture")
        assert window.mode_navigation_frame.isVisible() and work.ribbon.isHidden()
    finally:
        window.resize(size)
        window.current_language = language
        window.apply_language()


def test_weave_tree_preview_stops_at_selected_step(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    w.choose("network")
    e.fields[0].setCurrentIndex(7)
    base = e.nodes.copy()
    w.choose("modifiers")
    e.panel.kind.setCurrentText("Taper")
    e.panel.append_button.click()
    e.panel.modifiers[0].amount.setValue(-40)
    tapered = e.nodes.copy()
    assert not np.allclose(base, tapered)
    w.choose("density")
    e.density_panel.add.click()
    final = e.nodes.copy()
    assert not np.allclose(tapered, final)
    w.commit()
    assert [w.root.child(i).data(0, Qt.UserRole) for i in range(3)] == [
        "network", "modifiers", "density"]
    w.tree.setCurrentItem(w.items["network"])
    np.testing.assert_allclose(e.nodes, base)
    w.tree.setCurrentItem(w.items["modifiers"])
    np.testing.assert_allclose(e.nodes, tapered)
    assert not e.suppressed and w.items["density"].checkState(0) == Qt.Checked
    saved = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(saved, warnings)
    assert not warnings and e.features == ["network", "modifiers", "density"]
    np.testing.assert_allclose(e.nodes, tapered)
    w.commit()
    np.testing.assert_allclose(e.nodes, final)
    w.choose("modifiers")
    e.panel.modifiers[0].amount.setValue(-20)
    edited = e.nodes.copy()
    w.commit()
    assert not np.allclose(e.nodes, edited) and not np.allclose(e.nodes, final)
    w.choose("network")
    np.testing.assert_allclose(e.nodes, base)
    w.remove_feature("modifiers")
    w.choose("modifiers")
    assert e.features == ["network", "density", "modifiers"]
    w.commit()
    w.choose("network")
    e.fields[2].setValue(23)
    w.revert()
    w.choose("network")
    np.testing.assert_allclose(e.nodes, base)
    legacy = saved["workbench"]
    legacy.pop("ordered")
    legacy.pop("preview_step")
    legacy["features"].sort()
    e.restore(saved, warnings)
    assert not warnings and e.features == ["network", "density", "modifiers"]
    np.testing.assert_allclose(e.nodes, final)


def test_related_tools_and_shared_inputs(window):
    from PySide6.QtCore import QPoint, QTimer

    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    expected = {"profile": ("profile", "axis"), "modifiers": ("modifiers", "ffd"),
                "wrap": ("wrap", "cut", "frame", "straps")}
    assert {k for k, b in w.buttons.items() if b.menu()} == set(expected)

    def capture(key):
        QTest.qWait(70)
        if os.getenv("WEAVE_WORKBENCH_IMAGE"):
            w.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"] + "." + key + ".png")

    w.buttons["body"].click()
    capture("body")
    for key, shortcut in e.body.shortcuts.items():
        assert shortcut.menu().actions() == w.buttons[key].menu().actions()
    w.buttons["network"].click()
    capture("network")
    assert e.fields[1].isVisible() and e.fields[0].isVisible()
    e.fields[0].setCurrentIndex(1)
    e.fields[2].setValue(43)
    assert e.fields[2].isVisible() and e.body.diameter.value() == 43
    w.buttons["solid"].click()
    assert e.solid.width.isVisible() and not e.solid.top.isVisible()
    from ui_components.collapsible_group_box import CollapsibleGroupBox
    for group in w.sections.values():
        assert not group.findChildren(CollapsibleGroupBox)
    capture("solid")
    features = list(e.features)
    w.buttons["thickness"].click()
    assert e.solid.top.isVisible() and e.advanced.thick.plot.isVisible()
    capture("scaling")
    w.buttons["fem"].click()
    assert e.advanced.fem[0].isVisible() and not e.advanced.thick.plot.isVisible()
    assert e.features == features
    capture("fem")
    for key, members in expected.items():
        button = w.buttons[key]
        menu = button.menu()
        assert menu.actions() == [w.actions[k] for k in members]
        button.click()
        assert w.current == key

        def select_last():
            if menu.isVisible():
                if os.getenv("WEAVE_WORKBENCH_IMAGE"):
                    menu.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"] + "." + key + ".menu.png")
                QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(menu.actions()[-1]).center())
                menu.close()

        QTimer.singleShot(60, menu, select_last)
        QTimer.singleShot(1500, menu, menu.close)
        QTest.mouseClick(button, Qt.LeftButton, pos=QPoint(button.width()-4, button.height()//2))
        QTest.qWait(90)
        assert w.current == members[-1] and button.isChecked()
    w.buttons["wrap"].click()
    wrap = e.wrap
    wrap.controls["start"].setValue(10)
    wrap.controls["sweep"].setValue(180)
    assert wrap.controls["sweep"].isVisible() and not wrap.finish.isVisible()
    wrap.arc_input.setCurrentIndex(1)
    assert wrap.finish.value() == 190 and not wrap.controls["sweep"].isVisible()
    wrap.finish.setValue(220)
    capture("wrap")
    wrap.arc_input.setCurrentIndex(0)
    assert wrap.controls["sweep"].value() == 210 and not wrap.finish.isVisible()
    e.restore(None, [])


def test_weave_length_unit_entry(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    unit = w.unit_combo
    micro = "\u00b5m"

    def enter(field, text):
        field.setFocus()
        field.selectAll()
        QTest.keyClicks(field, text)
        QTest.keyClick(field, Qt.Key_Return)
        QApplication.processEvents()

    try:
        w.buttons["body"].click()
        QTest.qWait(100)
        assert unit.isVisible() and unit.currentText() == "mm"
        before = e.snapshot()
        unit.setCurrentText(micro)
        assert e.snapshot() == before
        assert e.body.diameter.text() == "60000" and micro in e.body.diameter.caption.text()
        enter(e.body.diameter, "42.125")
        assert e.size[0] == .042125
        w.buttons["network"].click()
        assert e.fields[2].text() == "42.125"
        assert e.fields[5].value() == int(e.fields[5].text())
        w.buttons["solid"].click()
        s = e.solid
        enter(s.width, "4.25")
        assert s.width.value() == .00425 and micro in s.width.caption.text()
        s.fill.setCurrentIndex(1)
        enter(s.wall, "0,75")
        assert s.wall.value() == .00075 and s.wall.text() == "0.75"
        assert window.sticky_mesh_unit_combo.currentText() == "um"
        assert window.sticky_mesh_input.value() == .375
        if os.getenv("WEAVE_WORKBENCH_IMAGE"):
            window.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"] + ".units.png")
        w.buttons["thickness"].click()
        enter(e.advanced.minimum, "0.625")
        assert e.design["limits"][0] == .000625
        assert e.solid.top.value() == 100
        w.buttons["profile"].click()
        assert "%" in e.panel.x.caption.text() and e.panel.x.factor == 1
        e.advanced.units.setCurrentIndex(1)
        assert micro in e.panel.x.caption.text() and e.panel.x.factor == 1000
        w.actions["axis"].trigger()
        enter(e.axis_panel.x, "-2.5")
        assert e.axis_panel.x.value() == -.0025
        w.choose("modifiers")
        e.panel.kind.setCurrentText("Wave")
        e.panel.append_button.click()
        amplitude = e.panel.modifiers[-1].amount
        assert amplitude.suffix().strip() == micro
        enter(amplitude, "2.5")
        assert amplitude.value() == .0025
        w.buttons["solid"].click()
        saved = e.snapshot()
        key = s.fingerprint()
        for _ in range(3):
            unit.setCurrentText("mm")
            assert s.width.text() == "0.00425" and s.wall.text() == "0.00075"
            unit.setCurrentText(micro)
            assert s.width.text() == "4.25" and s.wall.text() == "0.75"
        assert e.snapshot() == saved and s.fingerprint() == key
        assert w.settings.value("length_unit") == micro
        select_mode(window, "lattice", "Normal")
        assert window.sticky_mesh_unit_combo.currentText() == "mm"
        select_mode(window, "weave", "Weave")
        assert unit.currentText() == micro and s.width.text() == "4.25"
    finally:
        unit.setCurrentText("mm")
        e.restore(None, [])
