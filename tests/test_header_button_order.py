"""Exercise the current header and retained Science action."""
from test_bottom_workbench_layout import window as window


def test_about_button_is_before_science_button(window):
    """About precedes Settings; Science stays available without a header slot."""
    layout = window.header_frame.layout()
    assert layout.indexOf(window.btn_about) < layout.indexOf(window.btn_settings)
    assert window.btn_academics.isHidden()
    assert window.btn_academics.receivers("2clicked(bool)") > 0


def test_no_menu_row_and_objects_commands_remain_available(window):
    from PySide6.QtWidgets import QMenuBar

    assert not window.findChildren(QMenuBar)
    assert window.workspace_objects_button.menu() is None
    window.workspace_objects_button.click()
    assert window.workspace_objects_window.isVisible()
    assert window.workspace_object_add_button.accessibleName() == "Add the current model to Objects"
    window.workspace_objects_window.close()


def test_export_has_separate_objects_button(window):
    assert not hasattr(window, "header_output_button")
    actions = window.sticky_output_btn.menu().actions()
    layout = window.feature_workbench.command_bar.layout()
    assert 0 <= layout.indexOf(window.sticky_output_btn) < layout.indexOf(window.workspace_objects_control)
    assert window.workspace_objects_button.menu() is None
    assert all(action.text() != "DoE" for action in actions)


def test_rustmesh_opens_from_header_and_receives_selected_object(window, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    import pyvista as pv
    from services.workspace_objects import snapshot_surface
    from test_workspace_objects_ui import _wait

    launches = []
    library = window.workspace_objects
    record = library.add(snapshot_surface(pv.Cube(), "Box", "Normal", {}).value)
    monkeypatch.setattr("ui_components.workspace_objects_mixin.launch_rustmesh",
                        lambda objects, selected: launches.append((objects, selected)))
    QTest.mouseClick(window.btn_rustmesh, Qt.MouseButton.LeftButton)
    _wait(window)
    window.show_workspace_objects()
    popup = window.workspace_objects_window
    send = window.workspace_object_rustmesh_button
    try:
        window.workspace_object_list.setCurrentRow(-1)
        assert not send.isEnabled()
        window.workspace_object_list.setCurrentRow(0)
        assert send.isEnabled() and popup.rect().contains(send.geometry())
        QTest.mouseClick(send, Qt.MouseButton.LeftButton)
        _wait(window)
        assert not popup.isVisible()
        assert launches == [(library, None), (library, record.identifier)]
    finally:
        popup.close()
        library.remove(record.identifier)


def test_doe_opens_from_slot_before_printing(window, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    opened = []

    class Dialog:
        def __init__(self, owner):
            self.owner = owner

        def open_batch(self):
            opened.append("batch")

        def exec(self):
            opened.append(self.owner)

        def deleteLater(self):
            pass

    monkeypatch.setattr("ui_components.sample_naming.SampleNamingDialog", Dialog)
    tabs = window.main_tab_bar
    fdm_index = next(index for index in range(tabs.count()) if tabs.tabData(index) == "fdm")
    doe_slot = fdm_index - 1
    assert tabs.tabButton(doe_slot, tabs.ButtonPosition.LeftSide) is window.btn_doe
    assert not tabs.isTabEnabled(doe_slot)
    assert window.btn_doe.geometry().right() + 2 == tabs.tabRect(fdm_index).left()
    assert window.btn_doe.height() == tabs.height()
    selected = tabs.currentIndex()
    assert window.btn_doe.text() == "DoE"
    assert window.btn_doe.isVisible()
    QTest.mouseClick(window.btn_doe, Qt.MouseButton.LeftButton)
    assert opened == ["batch", window]
    assert tabs.currentIndex() == selected
    assert window.findChildren(QPushButton, "workspaceObjectsPlusButton") == [window.workspace_object_add_button]
    assert not window.findChildren(QPushButton, "sampleNamingButton")
