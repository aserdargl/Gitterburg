"""Exercise the current header and retained Science action."""
from test_bottom_workbench_layout import window as window


def test_about_button_is_before_science_button(window):
    """About precedes Settings; Science stays available without a header slot."""
    layout = window.header_frame.layout()
    assert layout.indexOf(window.btn_about) < layout.indexOf(window.btn_settings)
    assert window.btn_academics.isHidden()
    assert window.btn_academics.receivers("2clicked(bool)") > 0
    actions = window.menuBar().actions()
    help_action = next(action for action in actions if action.text() == "Help")
    help_menu = help_action.menu()
    assert [action.text() for action in help_menu.actions()] == ["Science", "About"]
