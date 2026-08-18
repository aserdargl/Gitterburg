from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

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
MAIN_NAV_ACTION_SEPARATOR_TEXT = "|"
MAIN_NAV_ACTION_SEPARATOR_WIDTH = 5
MAIN_TAB_WIDTH = 104
MAIN_TAB_HEIGHT = 34
MAIN_NAV_ACTION_WIDTHS = {
    "open_project": MAIN_TAB_HEIGHT,
    "save_project": MAIN_TAB_HEIGHT,
    "upload_geometry": MAIN_TAB_HEIGHT,
    "region_designer": 80,
    "clear_geometry": MAIN_TAB_HEIGHT,
    "settings": MAIN_TAB_HEIGHT,
}
SUB_TAB_WIDTH = 80
SUB_TAB_HEIGHT = 30
SUB_TAB_FRAME_MARGIN = 6
SUB_TAB_FRAME_HEIGHT = SUB_TAB_HEIGHT + (2 * SUB_TAB_FRAME_MARGIN)
SUB_TAB_ACTION_BUTTON_SIZE = SUB_TAB_HEIGHT
SUB_TAB_ACTION_SPACING = 4
WORKSPACE_TOOLS_HEIGHT = 60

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
            "Graded": "Cell Size",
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
            button.clicked.connect(lambda checked=False, tab_id=main_tab_id: self._on_main_tab_clicked(tab_id))
            self.app.main_tab_buttons[main_tab_id] = button
            layout.addWidget(button)
        layout.addStretch()
        action_separator = QLabel(MAIN_NAV_ACTION_SEPARATOR_TEXT)
        action_separator.setFixedWidth(MAIN_NAV_ACTION_SEPARATOR_WIDTH)
        action_separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        action_separator.setStyleSheet("color: #35475A; font-weight: 700;")
        layout.addWidget(action_separator)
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
        layout.setContentsMargins(SUB_TAB_FRAME_MARGIN, SUB_TAB_FRAME_MARGIN, SUB_TAB_FRAME_MARGIN, SUB_TAB_FRAME_MARGIN)
        layout.setSpacing(4)
        self.app.sub_tabs_frame = frame
        self.app.sub_tabs_layout = layout
        self.app.sub_tabs_buttons_layout = QHBoxLayout()
        self.app.sub_tabs_buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.app.sub_tabs_buttons_layout.setSpacing(4)
        self.app.sub_tabs_actions_layout = QHBoxLayout()
        self.app.sub_tabs_actions_layout.setContentsMargins(6, 0, 0, 0)
        self.app.sub_tabs_actions_layout.setSpacing(SUB_TAB_ACTION_SPACING)
        layout.addLayout(self.app.sub_tabs_buttons_layout)
        layout.addStretch()
        layout.addLayout(self.app.sub_tabs_actions_layout)
        self.app.sub_tab_buttons = {}
        frame.setFixedHeight(SUB_TAB_FRAME_HEIGHT)
        frame.setVisible(bool(self.app.sub_tabs_persistent))
        return frame

    def build_workspace_tools(self) -> QFrame:
        """Build the contextual toolbar that is independent from sub-tab navigation."""
        frame = QFrame()
        frame.setObjectName("PanelFrame")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.app.workspace_tools_frame = frame
        self.app.workspace_tools_layout = layout
        frame.hide()
        return frame

    def refresh_sub_tabs(self):
        self._clear_layout(self.app.sub_tabs_buttons_layout)
        self.app.sub_tab_buttons = {}
        modes = self.app.sub_tabs_by_main.get(self.app.current_main_tab, [])
        for mode in modes:
            button = self._build_sub_tab_button(mode)
            self.app.sub_tab_buttons[mode] = button
            self.app.sub_tabs_buttons_layout.addWidget(button)
        self._refresh_workspace_tools()
        self._apply_tab_styles()

    def attach_viewport_actions(self) -> None:
        """Place persistent viewport actions at the right edge of the sub-tab row."""
        layout = getattr(self.app, "sub_tabs_actions_layout", None)
        if layout is None:
            return
        self._clear_layout(layout, delete_widgets=False)
        for button in self._viewport_action_buttons():
            button.setFixedSize(SUB_TAB_ACTION_BUTTON_SIZE, SUB_TAB_ACTION_BUTTON_SIZE)
            layout.addWidget(button)

    def _viewport_action_buttons(self) -> tuple[QPushButton, ...]:
        return (self.app.export_btn,)

    def _build_sub_tab_button(self, mode: str) -> QPushButton:
        button = QPushButton(self._sub_tab_nav_title(mode, compact=True))
        button.setToolTip(self.app.mode_titles.get(mode, mode))
        button.setFixedSize(SUB_TAB_WIDTH, SUB_TAB_HEIGHT)
        button.clicked.connect(lambda checked=False, mode_id=mode: self._on_sub_tab_clicked(mode_id))
        return button

    def _on_main_tab_clicked(self, main_tab_id: str) -> None:
        self.app.switch_main_tab(main_tab_id)
        self.app.sub_tabs_frame.show()

    def _on_sub_tab_clicked(self, mode: str) -> None:
        self.app.switch_sub_tab(mode)
        if not self.app.sub_tabs_persistent:
            self.app.sub_tabs_frame.hide()

    def _refresh_workspace_tools(self) -> None:
        layout = getattr(self.app, "workspace_tools_layout", None)
        frame = getattr(self.app, "workspace_tools_frame", None)
        if layout is None or frame is None:
            return
        self._clear_layout(layout)
        if self.app.current_main_tab != MULTIPLE_MAIN_TAB:
            frame.hide()
            return
        self.app.page_builder._build_multiple_tools_bar(layout)
        layout.addStretch()
        frame.setFixedHeight(WORKSPACE_TOOLS_HEIGHT)
        frame.show()

    @staticmethod
    def _clear_layout(layout, delete_widgets: bool = True) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None and delete_widgets:
                widget.hide()
                widget.deleteLater()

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
        if hasattr(self.app, "workspace_tools_frame") and self.app.workspace_tools_frame is not None:
            self.app.workspace_tools_frame.setStyleSheet(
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
            button.setStyleSheet(self._sub_tab_button_style(active_palette, sub_font_px, mode == self.app.current_mode))

    @staticmethod
    def _sub_tab_button_style(palette: dict[str, str], font_px: int, active: bool) -> str:
        background = "#FFFDF8" if active else palette["base"]
        color = palette["active_text"] if active else palette["text"]
        border_width = 2 if active else 1
        return (
            f"QPushButton {{ background: {background}; color: {color}; font-size: {font_px}px; "
            f"font-weight: 700; border: {border_width}px solid {palette['base']}; border-radius: 6px; padding: 0px; }}"
            f"QPushButton:hover {{ background: #FFF7EA; color: {palette['active_text']}; }}"
        )
