from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from constants import C_BG_MAIN, C_BG_SOFT, C_BORDER, C_BTN_GREEN
from mode_catalog import FUSION_GROUPS

DEFAULT_MAIN_TAB_COLORS = {
    "regions": {"base": "#2F6F73", "text": "#F5FCFC", "active_text": "#174448"},
    "tpms": {"base": "#6E8F5B", "text": "#F9F7EF", "active_text": "#2B4721"},
    "auxetic": {"base": "#B56E4D", "text": "#FFF8F3", "active_text": "#6E351D"},
    "porous": {"base": "#6A8FA6", "text": "#F6FBFD", "active_text": "#264858"},
    "fusion": {"base": "#8A6FA8", "text": "#FAF7FD", "active_text": "#4E356A"},
}

DEFAULT_MAIN_BAR_BG = "#E7E3D4"
DEFAULT_SUB_BAR_BG = "#EEF2E7"
MAIN_TAB_WIDTH = 108
MAIN_TAB_HEIGHT = 40
SUB_TAB_HEIGHT = 38
CAD_SUB_TAB_HEIGHT = 30
FUSION_TAB_WIDTH = 86
FUSION_TAB_HEIGHT = 30


class NavigationBuilder:
    def __init__(self, app):
        self.app = app

    def _fusion_nav_title(self, mode: str) -> str:
        compact_titles = {
            "Linear": "Linear",
            "Sigmoid": "Sigmoid",
            "Radial": "Radial",
            "Periodic": "Periodic",
            "IQ Smooth Min": "IQ Min",
            "Threshold Grading": "Threshold",
            "R-Function": "R-Func",
            "Union": "Union",
            "Intersection": "Intersect",
            "Difference": "Diff",
            "Masking / Spatial Partitioning": "Masking",
        }
        return compact_titles.get(mode, self.app.mode_titles.get(mode, mode))

    def build_main_tabs(self):
        theme = getattr(self.app, "theme_colors", {})
        frame = QFrame()
        self.app.main_tabs_frame = frame
        frame.setObjectName("PanelFrame")
        frame.setStyleSheet(
            f"QFrame#PanelFrame {{ background: {theme.get('main_bar_bg', DEFAULT_MAIN_BAR_BG)}; "
            f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.app.main_tab_buttons = {}
        for main_tab_id, label in self.app.main_tabs:
            button = QPushButton(label)
            button.setFixedSize(MAIN_TAB_WIDTH, MAIN_TAB_HEIGHT)
            button.clicked.connect(lambda checked=False, tab_id=main_tab_id: self.app.switch_main_tab(tab_id))
            self.app.main_tab_buttons[main_tab_id] = button
            layout.addWidget(button)
        layout.addStretch()
        for button in (
            self.app.btn_open_project,
            self.app.btn_save_project,
            self.app.btn_upload_geometry,
            self.app.btn_clear_geometry,
        ):
            button.setFixedSize(88, MAIN_TAB_HEIGHT)
            layout.addWidget(button)
        return frame

    def build_sub_tabs(self):
        theme = getattr(self.app, "theme_colors", {})
        frame = QFrame()
        frame.setObjectName("PanelFrame")
        frame.setStyleSheet(
            f"QFrame#PanelFrame {{ background: {theme.get('sub_bar_bg', DEFAULT_SUB_BAR_BG)}; "
            f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.app.sub_tabs_frame = frame
        self.app.sub_tabs_layout = layout
        self.app.sub_tab_buttons = {}
        return frame

    def refresh_sub_tabs(self):
        theme = getattr(self.app, "theme_colors", {})
        while self.app.sub_tabs_layout.count():
            item = self.app.sub_tabs_layout.takeAt(0)
            if item.widget():
                if item.widget() is getattr(self.app, "sub_tabs_display_container", None):
                    item.widget().setParent(None)
                else:
                    item.widget().deleteLater()

        self.app.sub_tab_buttons = {}
        if self.app.current_main_tab == "fusion":
            if getattr(self.app, "sub_tabs_frame", None) is not None:
                self.app.sub_tabs_frame.setFixedHeight(86)
            self.app.sub_tabs_layout.setContentsMargins(8, 8, 8, 8)
            self.app.sub_tabs_layout.setSpacing(8)
            for group_name, modes in FUSION_GROUPS.items():
                group_widget = self._build_fusion_group(group_name, modes)
                self.app.sub_tabs_layout.addWidget(group_widget, 1)
            self.app.sub_tabs_layout.addStretch()
            if getattr(self.app, "sub_tabs_display_container", None) is not None:
                self.app.sub_tabs_layout.addWidget(self.app.sub_tabs_display_container, 0, Qt.AlignmentFlag.AlignRight)
            self._apply_tab_styles()
            return

        if getattr(self.app, "sub_tabs_frame", None) is not None:
            self.app.sub_tabs_frame.setFixedHeight(60)
            self.app.sub_tabs_frame.setStyleSheet(
                f"QFrame#PanelFrame {{ background: {theme.get('sub_bar_bg', DEFAULT_SUB_BAR_BG)}; "
                f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
            )

        if self.app.current_main_tab == "regions":
            if getattr(self.app, "sub_tabs_frame", None) is not None:
                self.app.sub_tabs_frame.setFixedHeight(50)
                self.app.sub_tabs_frame.setStyleSheet(
                    f"QFrame#PanelFrame {{ background: rgba(238,242,231,0.70); "
                    f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 6px; }}"
                )
            self.app.sub_tabs_layout.setContentsMargins(5, 5, 5, 5)
            self.app.sub_tabs_layout.setSpacing(5)
            cad_group = QFrame()
            cad_group.setObjectName("CADSubTabGroup")
            cad_group.setStyleSheet(
                "QFrame#CADSubTabGroup { background: rgba(255,253,248,0.72); "
                "border: 1px solid rgba(47,111,115,0.35); border-radius: 6px; }"
            )
            cad_layout = QHBoxLayout(cad_group)
            cad_layout.setContentsMargins(5, 4, 5, 4)
            cad_layout.setSpacing(5)
            label = QLabel("CAD Settings")
            label.setStyleSheet(
                "QLabel { color: rgba(47,111,115,0.78); font-weight: 700; "
                "font-size: 10px; border: none; background: transparent; }"
            )
            cad_layout.addWidget(label)
            for mode in self.app.sub_tabs_by_main.get(self.app.current_main_tab, []):
                title = self.app.mode_titles[mode]
                button = QPushButton(title)
                button.setFixedHeight(CAD_SUB_TAB_HEIGHT)
                button.setMinimumWidth(max(100, len(title) * 6 + 25))
                button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
                button.clicked.connect(lambda checked=False, mode_id=mode: self.app.switch_sub_tab(mode_id))
                self.app.sub_tab_buttons[mode] = button
                cad_layout.addWidget(button)
            self.app.sub_tabs_layout.addWidget(cad_group)
            self.app.sub_tabs_layout.addStretch()
            if getattr(self.app, "sub_tabs_display_container", None) is not None:
                self.app.sub_tabs_layout.addWidget(self.app.sub_tabs_display_container, 0, Qt.AlignmentFlag.AlignRight)
            self._apply_tab_styles()
            return

        self.app.sub_tabs_layout.setContentsMargins(8, 8, 8, 8)
        self.app.sub_tabs_layout.setSpacing(8)

        for mode in self.app.sub_tabs_by_main.get(self.app.current_main_tab, []):
            title = self.app.mode_titles[mode]
            button = QPushButton(title)
            button.setFixedHeight(SUB_TAB_HEIGHT)
            button.setMinimumWidth(max(82, len(title) * 7 + 28))
            button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda checked=False, mode_id=mode: self.app.switch_sub_tab(mode_id))
            self.app.sub_tab_buttons[mode] = button
            self.app.sub_tabs_layout.addWidget(button)
        self.app.sub_tabs_layout.addStretch()
        if getattr(self.app, "sub_tabs_display_container", None) is not None:
            self.app.sub_tabs_layout.addWidget(self.app.sub_tabs_display_container, 0, Qt.AlignmentFlag.AlignRight)
        self._apply_tab_styles()

    def _build_fusion_group(self, group_name: str, modes: list[str]) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(1)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)
        left_line = QFrame()
        left_line.setFrameShape(QFrame.Shape.HLine)
        left_line.setStyleSheet("color: rgba(81,65,97,0.30);")
        right_line = QFrame()
        right_line.setFrameShape(QFrame.Shape.HLine)
        right_line.setStyleSheet("color: rgba(81,65,97,0.30);")
        header = QLabel(group_name)
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setStyleSheet(
            "QLabel { color: rgba(81,65,97,0.72); font-weight: 700; "
            "padding: 0px 0 1px 0; border: none; background: transparent; }"
        )
        header_row.addWidget(left_line, 1)
        header_row.addWidget(header, 0)
        header_row.addWidget(right_line, 1)
        layout.addLayout(header_row)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for mode in modes:
            if mode not in self.app.sub_tabs_by_main.get("fusion", []):
                continue
            title = self._fusion_nav_title(mode)
            button = QPushButton(title)
            button.setFixedSize(FUSION_TAB_WIDTH, FUSION_TAB_HEIGHT)
            button.clicked.connect(lambda checked=False, mode_id=mode: self.app.switch_sub_tab(mode_id))
            self.app.sub_tab_buttons[mode] = button
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        return widget

    def refresh_theme(self):
        theme = getattr(self.app, "theme_colors", {})
        if hasattr(self.app, "main_tabs_frame") and self.app.main_tabs_frame is not None:
            self.app.main_tabs_frame.setStyleSheet(
                f"QFrame#PanelFrame {{ background: {theme.get('main_bar_bg', DEFAULT_MAIN_BAR_BG)}; "
                f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
            )
        if hasattr(self.app, "sub_tabs_frame") and self.app.sub_tabs_frame is not None:
            self.app.sub_tabs_frame.setStyleSheet(
                f"QFrame#PanelFrame {{ background: {theme.get('sub_bar_bg', DEFAULT_SUB_BAR_BG)}; "
                f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
            )
        self._apply_tab_styles()

    def _apply_tab_styles(self):
        tab_palettes = getattr(self.app, "tab_palettes", DEFAULT_MAIN_TAB_COLORS)
        main_font_px = int(getattr(self.app, "main_tab_font_size", 11))
        sub_font_px = int(getattr(self.app, "sub_tab_font_size", 10))
        active_palette = tab_palettes.get(
            self.app.current_main_tab,
            {"base": "#7A806A", "text": "#FAF8F2", "active_text": "#32402A"},
        )
        for tab_id, button in self.app.main_tab_buttons.items():
            palette = tab_palettes.get(tab_id, {"base": "#7A806A", "text": "#FAF8F2", "active_text": "#32402A"})
            if tab_id == self.app.current_main_tab:
                button.setStyleSheet(
                    f"QPushButton {{ background: #FFFDF8; font-weight: 700; color: {palette['active_text']}; font-size: {main_font_px}px; "
                    f"border: 2px solid {palette['base']}; border-radius: 7px; padding: 0px; }}"
                )
            else:
                button.setStyleSheet(
                    f"QPushButton {{ background: {palette['base']}; color: {palette['text']}; font-weight: 700; font-size: {main_font_px}px; "
                    f"border: 1px solid rgba(0,0,0,0.10); border-radius: 7px; padding: 0px; }}"
                    f"QPushButton:hover {{ background: #FFF7EA; color: {palette['active_text']}; border: 1.5px solid {palette['base']}; }}"
                )

        for mode, button in self.app.sub_tab_buttons.items():
            if self.app.current_main_tab == "regions":
                if mode == self.app.current_mode:
                    button.setStyleSheet(
                        f"QPushButton {{ background: #FFFDF8; font-weight: 700; color: {active_palette['active_text']}; "
                        f"font-size: {max(9, sub_font_px - 1)}px; border: 1.5px solid {active_palette['base']}; "
                        "border-radius: 5px; padding: 0px 8px; }}"
                    )
                else:
                    button.setStyleSheet(
                        f"QPushButton {{ background: rgba(47,111,115,0.16); color: {active_palette['active_text']}; "
                        f"font-weight: 700; font-size: {max(9, sub_font_px - 1)}px; "
                        f"border: 1px solid rgba(47,111,115,0.30); border-radius: 5px; padding: 0px 8px; }}"
                        f"QPushButton:hover {{ background: #FFF7EA; border: 1px solid {active_palette['base']}; }}"
                    )
                continue
            if mode == self.app.current_mode:
                button.setStyleSheet(
                    f"QPushButton {{ background: #FFFDF8; font-weight: 700; color: {active_palette['active_text']}; font-size: {sub_font_px}px; "
                    f"border: 1.5px solid {active_palette['base']}; border-radius: 7px; padding: 0px 10px; }}"
                )
            else:
                button.setStyleSheet(
                    f"QPushButton {{ background: {active_palette['base']}; color: {active_palette['text']}; font-weight: 600; font-size: {sub_font_px}px; "
                    f"border: 1px solid rgba(0,0,0,0.12); border-radius: 7px; padding: 0px 10px; }}"
                    f"QPushButton:hover {{ background: #FFF7EA; color: {active_palette['active_text']}; border: 1px solid {active_palette['base']}; }}"
                )
