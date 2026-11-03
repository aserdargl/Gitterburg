
from source_behavior_fixtures import behavior_window  # noqa: F401








def test_custom_strut_editor_is_not_exposed_from_settings(window):
    from PySide6.QtWidgets import QPushButton
    window._build_theme_dialog()
    assert not hasattr(window, "custom_strut_editor_button")
    assert not any("strut" in b.text().lower() for b in window.theme_dialog.findChildren(QPushButton))


def test_custom_strut_editor_is_owned_by_lattice_selector(window):
    from constants import CUSTOM_STRUT_ITEM
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    selector = window.inputs["Normal_type"]
    selector.setCurrentText(CUSTOM_STRUT_ITEM)
    buttons = [b for b in window.findChildren(__import__('PySide6.QtWidgets', fromlist=['QPushButton']).QPushButton) if b.text() == "Edit Custom Strut"]
    assert buttons
    assert any(not b.isHidden() for b in buttons)
