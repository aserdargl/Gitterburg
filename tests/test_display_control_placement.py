from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401

import re
import unittest


MATTE_PATH_PATTERN = re.compile(r"\bMatte\b|\bMATTE\b|matte_|_matte|MatteControlDialog|matte_control")


class DisplayControlPlacementTest(unittest.TestCase):
    """Regression checks for Display controls and removed matte paths."""










if __name__ == "__main__":
    unittest.main()


def test_designer_option_lives_in_display_dialog(window):
    from PySide6.QtWidgets import QPushButton
    window._build_appearance_dialog()
    button = window.designer_render_button
    assert button.text() == "Designer"
    assert window.designer_render_label.text() == "Designer"
    assert window.appearance_dialog.isAncestorOf(button)
    assert not window.header_frame.isAncestorOf(button)
    button.setChecked(True)
    assert window.designer_render_enabled is True
    button.setChecked(False)
    assert window.designer_render_enabled is False
    assert [b for b in window.appearance_dialog.findChildren(QPushButton) if b.text() == "Designer"] == [button]


def test_matte_paths_do_not_return(window):
    from PySide6.QtWidgets import QLabel, QPushButton
    window._build_appearance_dialog()
    window._build_theme_dialog()
    for dialog in (window.appearance_dialog, window.theme_dialog):
        assert not any("matte" in widget.text().lower() for widget in dialog.findChildren(QLabel) + dialog.findChildren(QPushButton))
    assert not any("matte" in key.lower() for key in window.collect_project_state()["appearance"])
    assert not any(MATTE_PATH_PATTERN.search(name) for name in vars(window))
