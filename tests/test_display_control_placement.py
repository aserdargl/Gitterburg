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

    def test_compact_display_group_drops_removed_controls(self) -> None:
        """Removed Cap and visual-refine controls must not return."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        display_block = source.split("display_layout = QVBoxLayout", maxsplit=1)[1]
        display_block = display_block.split("viewer_row.addWidget", maxsplit=1)[0]
        self.assertNotIn("section_cap", source.lower())
        self.assertNotIn("subd_button", source)
        self.assertNotIn("designer_render_button", display_block)
        self.assertNotIn("matte", display_block.lower())

    def test_right_toolbar_groups_keep_their_content_height(self) -> None:
        """Right toolbar groups must not collapse over their child buttons."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        toolbar_source = RIGHT_TOOLBAR_PATH.read_text(encoding="utf-8")
        self.assertIn("def fit_group_box_to_contents(group: QGroupBox) -> None:", toolbar_source)
        self.assertIn("group.setMaximumHeight(height)", toolbar_source)
        self.assertIn("fit_group_box_to_contents(self.view_group)", source)
        self.assertIn("fit_group_box_to_contents(self.axes_group)", source)
        self.assertIn("fit_group_box_to_contents(self.display_group)", source)
        self.assertIn("QTimer.singleShot(0, self._fit_right_toolbar_groups_to_contents)", source)
        self.assertNotIn("self.view_group.setMinimumHeight(self.view_group.sizeHint().height())", source)
        self.assertIn("RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 6", toolbar_source)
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

    def test_camera_view_controls_pair_iconic_iso_and_ortho(self) -> None:
        """ISO and ORTHO must share one compact icon row with accessible names."""
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "ui_components" / "render_camera_constants.py").read_text(encoding="utf-8")
        self.assertIn('"Front": "F"', constants_source)
        self.assertIn('ISO_CAMERA_VIEW: "ISO"', constants_source)
        self.assertIn('ORTHO_CAMERA_VIEW: "ORTHO"', constants_source)
        self.assertIn('ISO_CAMERA_VIEW: "camera_iso.svg"', constants_source)
        self.assertIn('ORTHO_CAMERA_VIEW: "camera_ortho.svg"', constants_source)
        self.assertIn("CAMERA_VIEW_CONTROL_WIDTH = 57", constants_source)
        self.assertIn("CAMERA_VIEW_PAIR_BUTTON_WIDTH = 28", constants_source)
        self.assertIn("CAMERA_VIEW_PAIR_SPACING = 1", constants_source)
        self.assertIn("CAMERA_VIEW_PAIR_BUTTON_WIDTH", layout_source)
        self.assertIn("row_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)", layout_source)
        self.assertIn("row_layout.setSpacing(CAMERA_VIEW_PAIR_SPACING)", layout_source)
        self.assertIn("rotate_row.setSpacing(CAMERA_VIEW_PAIR_SPACING)", layout_source)
        self.assertIn("btn.setFixedSize(CAMERA_VIEW_PAIR_BUTTON_WIDTH, CAMERA_VIEW_BUTTON_HEIGHT)", layout_source)
        self.assertIn("axes_layout.setSpacing(3)", layout_source)
        self.assertIn("row_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)", layout_source)
        self.assertIn("row_layout.setSpacing(CAMERA_VIEW_PAIR_SPACING)", layout_source)
        self.assertIn("axis_button_style(checked=False, radius=8, font_weight=400)", layout_source)
        self.assertIn("camera_view_rows[index // 2].addWidget(btn)", layout_source)
        self.assertIn('btn.setText("" if icon_name else CAMERA_VIEW_BUTTON_LABELS[name])', layout_source)
        self.assertIn("btn.setAccessibleName(CAMERA_VIEW_BUTTON_LABELS[name])", layout_source)
        self.assertIn("set_button_family(btn, ButtonFamily.VIEW_TOOL)", layout_source)
        self.assertIn("view_group_layout.addLayout(camera_view_layout)", layout_source)
        self.assertNotIn("self.view_group.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH + 10)", layout_source)
        self.assertIn("btn.setToolTip(name)", layout_source)

    def test_render_button_is_directly_below_iso(self) -> None:
        """Render must use a dedicated full-width button below the ISO control."""
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "ui_components" / "render_camera_constants.py").read_text(encoding="utf-8")
        iso_index = layout_source.index("view_group_layout.addLayout(camera_view_layout)")
        render_index = layout_source.index("self.render_button = make_view_tool_button")
        axes_index = layout_source.index('self.axes_group = QGroupBox("Axes")')
        self.assertLess(iso_index, render_index)
        self.assertLess(render_index, axes_index)
        self.assertIn('RENDER_VIEW_BUTTON_LABEL = "RENDER"', constants_source)
        self.assertIn("self.render_button.clicked.connect(self.show_render_settings)", layout_source)
        self.assertIn('self.view_group = QGroupBox("View")', layout_source)
        self.assertNotIn("lambda _global_pos: self.show_render_settings()", layout_source)
        self.assertNotIn('VEDO_VIEW_BUTTON_LABEL = "VEDO"', constants_source)

    def test_right_toolbar_background_matches_group_interior(self) -> None:
        """Right toolbar background must use the same panel color as View controls."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        toolbar_source = RIGHT_TOOLBAR_PATH.read_text(encoding="utf-8")
        self.assertIn("C_BG_PANEL", toolbar_source)
        self.assertIn("RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME", source)
        self.assertIn("RIGHT_TOOLBAR_SCROLL_OBJECT_NAME", source)
        self.assertIn("cam_controls.setObjectName(RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME)", source)
        self.assertIn("cam_scroll.setObjectName(RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)", source)
        self.assertIn("cam_scroll.setStyleSheet(right_toolbar_background_style())", source)
        self.assertNotIn("cam_scroll.setStyleSheet(\"QScrollArea { background: transparent; border: none; }\")", source)
        self.assertNotIn("cam_scroll.viewport().setAutoFillBackground(False)", source)


if __name__ == "__main__":
    unittest.main()
