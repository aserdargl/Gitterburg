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
    assert window.workspace_objects_button.menu() is window.workspace_objects_menu
    actions = window.workspace_objects_menu.actions()
    assert [action.text() for action in actions if not action.isSeparator()] == [
        "Add Object...", "Send current to Texture...", "Delete Object",
    ]
    assert actions[-1].isSeparator()
    assert not actions[-2].isEnabled()


def test_export_menu_ends_with_objects_and_sample_settings(window, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    opened = []
    monkeypatch.setattr("ui_components.sample_naming.SampleNamingDialog",
                        lambda owner: type("Dialog", (), {"exec": lambda self: opened.append(owner)})())
    assert not hasattr(window, "header_output_button")
    for button in (window.sticky_output_btn,):
        actions = button.menu().actions()
        assert actions[-2].menu() is window.workspace_objects_menu
        assert actions[-1].objectName() == "sampleSettingsAction"
        actions[-1].trigger()
    assert opened == [window]
    assert not window.findChildren(QPushButton, "workspaceObjectsPlusButton")
    assert not window.findChildren(QPushButton, "sampleNamingButton")
