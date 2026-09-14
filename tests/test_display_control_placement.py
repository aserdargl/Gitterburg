from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MATTE_PATH_PATTERN = re.compile(r"\bMatte\b|\bMATTE\b|matte_|_matte|MatteControlDialog|matte_control")
APP_FILES_WITHOUT_MATTE = (
    ROOT / "constants.py",
    ROOT / "ui_components" / "appearance_section_mixin.py",
    ROOT / "ui_components" / "appearance_theme_mixin.py",
    ROOT / "ui_components" / "main_window_geometry_project_mixin.py",
    ROOT / "ui_components" / "main_window_layout.py",
    ROOT / "ui_components" / "main_window_state.py",
    ROOT / "ui_components" / "main_window_state_constants.py",
    ROOT / "ui_components" / "render_export_mixin.py",
    ROOT / "ui_components" / "render_scalar_mixin.py",
)
APPEARANCE_PATH = ROOT / "ui_components" / "appearance_section_mixin.py"
LAYOUT_PATH = ROOT / "ui_components" / "main_window_layout.py"
RIGHT_TOOLBAR_PATH = ROOT / "ui_components" / "right_toolbar_controls.py"


class DisplayControlPlacementTest(unittest.TestCase):
    """Regression checks for Display controls and removed matte paths."""

    def test_matte_paths_do_not_return(self) -> None:
        """Matte must not return through UI, project state, render, or constants."""
        for path in APP_FILES_WITHOUT_MATTE:
            source = path.read_text(encoding="utf-8")
            self.assertIsNone(MATTE_PATH_PATTERN.search(source), f"{path.name} still contains a matte path.")

    def test_designer_option_lives_in_display_dialog(self) -> None:
        """Designer render must be controlled from the Display dialog only."""
        appearance_source = APPEARANCE_PATH.read_text(encoding="utf-8")
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn('self.designer_render_label = QLabel("Designer")', appearance_source)
        self.assertIn('self.designer_render_button = QPushButton("Designer")', appearance_source)
        self.assertIn("self.designer_render_button.toggled.connect(self.on_designer_render_toggled)", appearance_source)
        self.assertIn("appearance_layout.addWidget(self.designer_render_button", appearance_source)
        self.assertNotIn('make_display_toggle_button("Designer"', layout_source)
        self.assertNotIn("addWidget(self.designer_render_button)", layout_source)








if __name__ == "__main__":
    unittest.main()
