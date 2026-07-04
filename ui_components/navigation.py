from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from constants import C_BORDER
from services.multiple_design_constants import MULTIPLE_MAIN_TAB

DEFAULT_MAIN_TAB_COLORS = {
    "advanced": {"base": "#5E6F8F", "text": "#F8FAFF", "active_text": "#273A62"},
    "regions": {"base": "#2F6F73", "text": "#F5FCFC", "active_text": "#174448"},
    "mesh": {"base": "#546A76", "text": "#F8FBFC", "active_text": "#273B46"},
    "texture": {"base": "#A85A6A", "text": "#FFFDF9", "active_text": "#541C27"},
    "tpms": {"base": "#6E8F5B", "text": "#F9F7EF", "active_text": "#2B4721"},
    "porous": {"base": "#6A8FA6", "text": "#F6FBFD", "active_text": "#264858"},
    "multiple": {"base": "#7F8668", "text": "#FFFDF7", "active_text": "#3B4226"},
    "fusion": {"base": "#8A6FA8", "text": "#FAF7FD", "active_text": "#4E356A"},
    "printing": {"base": "#5F756B", "text": "#F7FBF7", "active_text": "#2F4238"},
}

DEFAULT_MAIN_BAR_BG = "#E7E3D4"
DEFAULT_SUB_BAR_BG = "#EEF2E7"
MAIN_NAV_MARGIN = 8
MAIN_NAV_SPACING = 3
MAIN_TAB_WIDTH = 60
MAIN_TAB_HEIGHT = 40
MAIN_NAV_ACTION_WIDTHS = {
    "open_project": 74,
    "save_project": 74,
    "upload_geometry": 78,
    "region_designer": 80,
    "clear_geometry": 74,
    "settings": MAIN_TAB_HEIGHT,
}
SUB_TAB_WIDTH = 80
SUB_TAB_HEIGHT = 35
SUB_TAB_MODE_WIDTHS = {
    "Hybrid": 68,
}
SUB_TAB_COMPACT_WIDTH = 72
SUB_TAB_COMPACT_THRESHOLD = 9
SUB_TAB_SPACING = 8
SUB_TAB_COMPACT_SPACING = 5
SUB_TABS_DISPLAY_CONTAINER_WIDTH = 290

class NavigationBuilder:
    def __init__(self, app):
        self.app = app

    @staticmethod
    def _main_tab_nav_title(tab_id: str, label: str) -> str:
        compact_titles = {
            "advanced": "Adv",
            "printing": "3D",
            "texture": "Texture",
        }
        return compact_titles.get(tab_id, label)

    def _sub_tab_nav_title(self, mode: str, compact: bool) -> str:
        if not compact:
            return self.app.mode_titles[mode]
        compact_titles = {
            "Anisotropic": "Aniso",
            "Graded": "Graded",
            "Cell Size Grading": "Graded",
            "Hierarchic": "Hier.",
            "Wall Layers": "Walls",
            "Core Layers": "Core",
            "Custom Field": "Custom",
        }
        return compact_titles.get(mode, self.app.mode_titles[mode])

    def build_main_tabs(self):
        theme = getattr(self.app, "ui_theme", {})
        frame = QFrame()
        self.app.main_tabs_frame = frame
        frame.setObjectName("PanelFrame")
        frame.setStyleSheet(
            f"QFrame#PanelFrame {{ background: {theme.get('main_bar_bg', DEFAULT_MAIN_BAR_BG)}; "
            f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(MAIN_NAV_MARGIN, MAIN_NAV_MARGIN, MAIN_NAV_MARGIN, MAIN_NAV_MARGIN)
        layout.setSpacing(MAIN_NAV_SPACING)
        self.app.main_tab_buttons = {}
        for main_tab_id, label in self.app.main_tabs:
            button = QPushButton(self._main_tab_nav_title(main_tab_id, label))
            button.setToolTip(label)
            button.setFixedSize(MAIN_TAB_WIDTH, MAIN_TAB_HEIGHT)
            button.clicked.connect(lambda checked=False, tab_id=main_tab_id: self.app.switch_main_tab(tab_id))
            self.app.main_tab_buttons[main_tab_id] = button
            layout.addWidget(button)
        layout.addStretch()
        for button, width in (
            (self.app.btn_open_project, MAIN_NAV_ACTION_WIDTHS["open_project"]),
            (self.app.btn_save_project, MAIN_NAV_ACTION_WIDTHS["save_project"]),
            (self.app.btn_upload_geometry, MAIN_NAV_ACTION_WIDTHS["upload_geometry"]),
            (self.app.btn_region_designer, MAIN_NAV_ACTION_WIDTHS["region_designer"]),
            (self.app.btn_clear_geometry, MAIN_NAV_ACTION_WIDTHS["clear_geometry"]),
            (self.app.btn_settings, MAIN_NAV_ACTION_WIDTHS["settings"]),
        ):
            button.setFixedSize(width, MAIN_TAB_HEIGHT)
            button.setProperty("_gitterburg_header_button", True)
            layout.addWidget(button)
        return frame

    def build_sub_tabs(self):
        theme = getattr(self.app, "ui_theme", {})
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

    @staticmethod
    def _remove_sub_tab_widget(widget: QWidget) -> None:
        if widget is None:
            return
        widget.hide()
        widget.setParent(None)
        widget.deleteLater()

    def refresh_sub_tabs(self):
        theme = getattr(self.app, "ui_theme", {})
        while self.app.sub_tabs_layout.count():
            item = self.app.sub_tabs_layout.takeAt(0)
            widget = item.widget()
            if widget is None:
                continue
            if widget is getattr(self.app, "sub_tabs_display_container", None):
                widget.setParent(None)
            else:
                self._remove_sub_tab_widget(widget)

        self.app.sub_tab_buttons = {}
        if self.app.current_main_tab == MULTIPLE_MAIN_TAB:
            self._refresh_multiple_tools_bar(theme)
            return
        if self.app.current_main_tab == "fusion":
            if getattr(self.app, "sub_tabs_frame", None) is not None:
                self.app.sub_tabs_frame.setFixedHeight(60)
                self.app.sub_tabs_frame.setStyleSheet(
                    f"QFrame#PanelFrame {{ background: {theme.get('sub_bar_bg', DEFAULT_SUB_BAR_BG)}; "
                    f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
                )
            self.app.sub_tabs_layout.setContentsMargins(MAIN_NAV_MARGIN, MAIN_NAV_MARGIN, MAIN_NAV_MARGIN, MAIN_NAV_MARGIN)
            self.app.sub_tabs_layout.setSpacing(SUB_TAB_SPACING)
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

        modes = self.app.sub_tabs_by_main.get(self.app.current_main_tab, [])
        compact = len(modes) > SUB_TAB_COMPACT_THRESHOLD
        self.app.sub_tabs_layout.setContentsMargins(8, 8, 8, 8)
        self.app.sub_tabs_layout.setSpacing(SUB_TAB_COMPACT_SPACING if compact else SUB_TAB_SPACING)

        for mode in modes:
            title = self._sub_tab_nav_title(mode, compact)
            button = QPushButton(title)
            default_width = SUB_TAB_COMPACT_WIDTH if compact else SUB_TAB_WIDTH
            button.setFixedSize(SUB_TAB_MODE_WIDTHS.get(mode, default_width), SUB_TAB_HEIGHT)
            button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda checked=False, mode_id=mode: self.app.switch_sub_tab(mode_id))
            self.app.sub_tab_buttons[mode] = button
            self.app.sub_tabs_layout.addWidget(button)
        self.app.sub_tabs_layout.addStretch()
        if getattr(self.app, "sub_tabs_display_container", None) is not None:
            self.app.sub_tabs_layout.addWidget(self.app.sub_tabs_display_container, 0, Qt.AlignmentFlag.AlignRight)
        self._apply_tab_styles()

    def _refresh_multiple_tools_bar(self, theme: dict) -> None:
        if getattr(self.app, "sub_tabs_frame", None) is not None:
            self.app.sub_tabs_frame.setFixedHeight(60)
            self.app.sub_tabs_frame.setStyleSheet(
                f"QFrame#PanelFrame {{ background: {theme.get('sub_bar_bg', DEFAULT_SUB_BAR_BG)}; "
                f"border: 1px solid {theme.get('border', C_BORDER)}; border-radius: 8px; }}"
            )
        self.app.sub_tabs_layout.setContentsMargins(8, 8, 8, 8)
        self.app.sub_tabs_layout.setSpacing(6)
        self.app.page_builder._build_multiple_tools_bar(self.app.sub_tabs_layout)
        self.app.sub_tabs_layout.addStretch()
        if getattr(self.app, "sub_tabs_display_container", None) is not None:
            self.app.sub_tabs_layout.addWidget(self.app.sub_tabs_display_container, 0, Qt.AlignmentFlag.AlignRight)
        self._apply_tab_styles()

    def refresh_theme(self):
        theme = getattr(self.app, "ui_theme", {})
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
                    f"QPushButton {{ background: #FFFDF8; font-weight: 400; color: {palette['active_text']}; font-size: {main_font_px}px; "
                    f"border: 2px solid {palette['base']}; border-radius: 7px; padding: 0px; text-align: center; }}"
                )
            else:
                button.setStyleSheet(
                    f"QPushButton {{ background: {palette['base']}; color: {palette['text']}; font-weight: 400; font-size: {main_font_px}px; "
                    f"border: 1px solid rgba(0,0,0,0.10); border-radius: 7px; padding: 0px; text-align: center; }}"
                    f"QPushButton:hover {{ background: #FFF7EA; color: {palette['active_text']}; border: 1.5px solid {palette['base']}; }}"
                )

        for mode, button in self.app.sub_tab_buttons.items():
            if mode == self.app.current_mode:
                button.setStyleSheet(
                    f"QPushButton {{ background: #FFFDF8; font-weight: 700; color: {active_palette['active_text']}; font-size: {sub_font_px}px; "
                    f"border: 1.5px solid {active_palette['base']}; border-radius: 7px; padding: 0px; }}"
                )
            else:
                button.setStyleSheet(
                    f"QPushButton {{ background: {active_palette['base']}; color: {active_palette['text']}; font-weight: 600; font-size: {sub_font_px}px; "
                    f"border: 1px solid rgba(0,0,0,0.12); border-radius: 7px; padding: 0px; }}"
                    f"QPushButton:hover {{ background: #FFF7EA; color: {active_palette['active_text']}; border: 1px solid {active_palette['base']}; }}"
                )
