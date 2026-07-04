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

    def test_compact_display_row_keeps_only_subd_and_cap(self) -> None:
        """The compact Display row must not grow old Designer or Matte buttons."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        row_block = source.split("display_toggle_row = QWidget()", maxsplit=1)[1]
        row_block = row_block.split("self.section_button =", maxsplit=1)[0]
        self.assertIn("display_toggle_row_layout.addWidget(self.subd_button)", row_block)
        self.assertIn("display_toggle_row_layout.addWidget(self.section_cap_button)", row_block)
        self.assertNotIn("designer_render_button", row_block)
        self.assertNotIn("matte", row_block.lower())

    def test_right_toolbar_groups_keep_their_content_height(self) -> None:
        """Right toolbar groups must not collapse over their child buttons."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn("self.view_group.setMinimumHeight(self.view_group.sizeHint().height())", source)
        self.assertIn("self.axes_group.setMinimumHeight(self.axes_group.sizeHint().height())", source)
        self.assertIn("self.display_group.setMinimumHeight(self.display_group.sizeHint().height())", source)
        self.assertIn("cam_scroll = QScrollArea()", source)
        self.assertIn("cam_scroll.setWidget(cam_controls)", source)
        self.assertNotIn("viewer_row.addLayout(cam_col)", source)


if __name__ == "__main__":
    unittest.main()
