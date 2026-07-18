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
        self.assertIn("def _fit_group_box_to_contents(group: QGroupBox) -> None:", source)
        self.assertIn("group.setMaximumHeight(height)", source)
        self.assertIn("_fit_group_box_to_contents(self.view_group)", source)
        self.assertIn("_fit_group_box_to_contents(self.axes_group)", source)
        self.assertIn("_fit_group_box_to_contents(self.display_group)", source)
        self.assertIn("QTimer.singleShot(0, self._fit_right_toolbar_groups_to_contents)", source)
        self.assertNotIn("self.view_group.setMinimumHeight(self.view_group.sizeHint().height())", source)
        self.assertIn("RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 6", source)
        self.assertIn(
            "view_group_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)",
            source,
        )
        self.assertIn("display_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)", source)
        self.assertNotIn("view_group_layout.setContentsMargins(5, 10, 5, 0)", source)
        self.assertIn("cam_scroll = QScrollArea()", source)
        self.assertIn("cam_scroll.setWidget(cam_controls)", source)
        self.assertNotIn("viewer_row.addLayout(cam_col)", source)

    def test_right_toolbar_titles_use_panel_background_chip(self) -> None:
        """View, Axes, and Display title backgrounds must match the panel."""
        style_source = (ROOT / "ui_components" / "button_styles.py").read_text(encoding="utf-8")
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn("QGroupBox::title", style_source)
        self.assertIn("C_BG_PANEL", style_source)
        self.assertIn("background: {C_BG_PANEL}", style_source)
        self.assertNotIn("background: transparent", style_source)
        self.assertIn(
            "view_group_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)",
            layout_source,
        )

    def test_right_toolbar_background_matches_group_interior(self) -> None:
        """Right toolbar background must use the same panel color as View controls."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn("C_BG_PANEL", source)
        self.assertIn("RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME", source)
        self.assertIn("RIGHT_TOOLBAR_SCROLL_OBJECT_NAME", source)
        self.assertIn("cam_controls.setObjectName(RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME)", source)
        self.assertIn("cam_scroll.setObjectName(RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)", source)
        self.assertIn("cam_scroll.setStyleSheet(_right_toolbar_background_style())", source)
        self.assertNotIn("cam_scroll.setStyleSheet(\"QScrollArea { background: transparent; border: none; }\")", source)
        self.assertNotIn("cam_scroll.viewport().setAutoFillBackground(False)", source)


if __name__ == "__main__":
    unittest.main()
