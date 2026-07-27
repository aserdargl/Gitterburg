"""Regression coverage for removal of the global UI Edit context menu."""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REMOVED_LABELS = ("Quick Edit", "Advanced Edit", "Export All UI Changes")
REMOVED_PATHS = (
    "_show_ui_edit_context_menu",
    "_open_ui_edit_inspector",
    "_open_ui_edit_advanced",
    "export_ui_edit_changes",
    "WINDOW_GEOMETRY_KEY_UI_EDIT_INSPECTOR_DIALOG",
)


class UiEditContextMenuRemovalTests(unittest.TestCase):
    """Prevent the removed edit menu and its fallback paths from returning."""

    def test_removed_menu_labels_and_paths_do_not_return(self) -> None:
        """No source, dialog, or settings fallback may recreate removed actions."""
        source = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                ROOT / "constants.py",
                ROOT / "ui_components" / "appearance_theme_mixin.py",
                ROOT / "ui_components" / "ui_edit_mixin.py",
                ROOT / "ui_components" / "ui_edit_inspector_mixin.py",
            )
        )
        for value in (*REMOVED_LABELS, *REMOVED_PATHS):
            self.assertNotIn(value, source)

    def test_right_click_falls_through_when_no_feature_override_handles_it(self) -> None:
        """Generic right-click handling must not consume M or other custom menus."""
        source = (ROOT / "ui_components" / "ui_edit_inspector_mixin.py").read_text(encoding="utf-8")
        block = source.split("def eventFilter", 1)[1].split("if not getattr", 1)[0]
        self.assertIn("return super().eventFilter(obj, event)", block)


if __name__ == "__main__":
    unittest.main()

