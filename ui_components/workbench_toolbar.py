"""Classic Windows command bar for the main engineering workbench."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QStyle

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from services.application_edition_constants import PUBLIC_RELEASE_CAD_MAIN_TAB_ID
from services.application_edition_policy import is_main_tab_available
from .compact_button_tooltips import set_language_button_purpose
from .feature_workbench_constants import (
    WORKBENCH_PROJECT_ICON_BUTTON_WIDTH,
    WORKBENCH_TOOLBAR_HEIGHT,
)
from .icon_button_constants import IconName
from .navigation_constants import MAIN_MODE_TAB_HEIGHT, MAIN_MODE_TAB_TOTAL_WIDTH
from .navigation_styles import main_tab_action_style, mode_navigation_stylesheet
from .workbench_styles import command_button_style, workbench_stylesheet
from .window_pin import install_window_pin


class _ToolbarFrame(QFrame):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.builder.fit_navigation()


class WorkbenchToolbar:
    """Build and connect the main command surface."""

    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> QFrame:
        """Build the command bar without a separate menu row."""
        self._build_objects_menu(QMenu("Objects", self.app))
        install_window_pin(self.app)
        frame = self._frame()
        layout = self._layout(frame)
        self._create_compatibility_labels()
        self._create_header_actions()
        self._add_project_actions(layout)
        self._add_main_navigation(layout)
        self._add_utility_actions(layout)
        return frame

    def _frame(self) -> QFrame:
        frame = _ToolbarFrame()
        frame.builder = self
        frame.setObjectName("WorkbenchToolbar")
        frame.setFixedHeight(WORKBENCH_TOOLBAR_HEIGHT)
        frame.setStyleSheet(workbench_stylesheet())
        self.app.header_frame = frame
        return frame

    def _layout(self, frame: QFrame) -> QHBoxLayout:
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(4)
        return layout

    def _create_compatibility_labels(self) -> None:
        self.app.title_label = QLabel(self.app.brand.display_name)
        self.app.subtitle_label = QLabel("")
        self.app.subtitle_label.hide()
        self.app.imported_geometry_label = QLabel("")
        self.app.imported_geometry_label.hide()

    def _create_header_actions(self) -> None:
        self.app.btn_open_project = self._project_icon_button(IconName.OPEN_PROJECT, C_BTN_BLUE, self.app.open_project)
        self.app.btn_save_project = self._project_icon_button(IconName.SAVE_PROJECT, C_BTN_BEIGE, self.app.save_project)
        self.app.btn_upload_geometry = self._project_icon_button(IconName.UPLOAD_GEOMETRY, C_BTN_GREEN, self.app.upload_custom_geometry)
        self.app.btn_upload_geometry.setIcon(self.app.btn_upload_geometry.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
        self.app.btn_upload_geometry.setStyleSheet(command_button_style("neutral"))
        self.app.btn_clear_geometry = self._project_icon_button(IconName.NEW_PROJECT, C_BTN_RED, self.app.clear_active_workspace)
        self._create_secondary_actions()

    def _project_icon_button(self, icon: IconName, color: str, callback: Callable) -> QPushButton:
        button = self.app._make_header_icon_button(icon, color)
        button.setFixedSize(WORKBENCH_PROJECT_ICON_BUTTON_WIDTH, MAIN_MODE_TAB_HEIGHT)
        button.setObjectName("WorkbenchCommand")
        button.clicked.connect(callback)
        return button

    def _create_secondary_actions(self) -> None:
        self.app.btn_settings = self._main_tab_action("Settings", self.app.open_theme_dialog)
        self.app.btn_about = self._main_tab_action("About", self.app.show_about)
        for button, icon, purpose in (
            (self.app.btn_settings, QStyle.StandardPixmap.SP_FileDialogDetailedView, "Settings"),
            (self.app.btn_about, QStyle.StandardPixmap.SP_MessageBoxInformation, "About"),
        ):
            button.setText("")
            button.setIcon(button.style().standardIcon(icon))
            button.setToolTip(purpose)
            button.setAccessibleName(purpose)
            button.setFixedWidth(28)
        self.app.btn_academics = self._hidden_button("Science", self.app.show_academics)
        self.app.btn_en = self._language_button("EN")
        self.app.btn_tr = self._language_button("TR")
        self.app.btn_region_designer = self._main_tab_action("Regions", self.app.open_region_studio)
        enabled = is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)
        self.app.btn_region_designer.setEnabled(enabled)

    def _main_tab_action(self, text: str, callback: Callable) -> QPushButton:
        """Build an action with the shared main-tab visual contract."""
        button = QPushButton(text)
        button.setObjectName("MainTabAction")
        button.setProperty("_gitterburg_header_button", True)
        button.setFixedSize(MAIN_MODE_TAB_TOTAL_WIDTH, MAIN_MODE_TAB_HEIGHT)
        button.setStyleSheet(main_tab_action_style())
        button.clicked.connect(callback)
        return button

    def _hidden_button(self, text: str, callback: Callable) -> QPushButton:
        button = QPushButton(text, self.app.header_frame)
        button.clicked.connect(callback)
        button.hide()
        return button

    def _language_button(self, language: str) -> QPushButton:
        button = self._hidden_button(language, lambda: self.app.set_language(language))
        set_language_button_purpose(button, language)
        return button

    def _add_project_actions(self, layout: QHBoxLayout) -> None:
        for button in self._project_buttons():
            layout.addWidget(button)
        self._add_separator(layout)

    def _add_main_navigation(self, layout: QHBoxLayout) -> None:
        layout.addWidget(self.app.main_tab_bar)

    def _project_buttons(self) -> tuple[QPushButton, ...]:
        return (
            self.app.btn_clear_geometry,
            self.app.btn_open_project,
            self.app.btn_save_project,
            self.app.btn_upload_geometry,
        )

    def _add_utility_actions(self, layout: QHBoxLayout) -> None:
        layout.addStretch(1)
        objects = self.app.build_workspace_objects_button()
        objects.setFixedSize(76, MAIN_MODE_TAB_HEIGHT)
        objects.setProperty("_gitterburg_keep_button_size", True)
        objects.setStyleSheet(main_tab_action_style())
        layout.addWidget(objects)
        self.app.btn_region_designer.setFixedWidth(68)
        if self.app.btn_region_designer.isEnabled():
            layout.addWidget(self.app.btn_region_designer)
        layout.addWidget(self.app.btn_about)
        layout.addWidget(self.app.btn_settings)
        if not self.app.window_pin_button.isWindow():
            layout.addWidget(self.app.window_pin_button)

    def fit_navigation(self):
        """Fit actual toolbar space; full tab names remain in accessible tooltips."""
        frame = self.app.header_frame
        layout = frame.layout()
        bar = self.app.main_tab_bar
        margins = layout.contentsMargins()
        occupied = sum(layout.itemAt(i).widget().width() for i in range(layout.count())
                       if layout.itemAt(i).widget() is not None and layout.itemAt(i).widget() is not bar)
        available = frame.width() - margins.left() - margins.right() - occupied - layout.spacing() * (layout.count() - 1)
        width = max(56, min(MAIN_MODE_TAB_TOTAL_WIDTH, available // max(1, bar.count()) - 1))
        compact = width < 86
        for i, (tab_id, label) in enumerate(self.app.main_tabs):
            short = {"lattice": "Lattice", "printing": "Printing"}.get(tab_id, label)
            target = short if compact else label
            if bar.tabText(i) != target:
                bar.setTabText(i, target)
            bar.setTabToolTip(i, label)
            bar.setAccessibleName("Mode")
        style = mode_navigation_stylesheet() + f"QTabBar#MainModeTabs::tab {{ width: {width - 12}px; }}"
        if bar.styleSheet() != style:
            bar.setStyleSheet(style)
        bar.setFixedWidth((width + 1) * bar.count())

    def _add_separator(self, layout: QHBoxLayout) -> None:
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(separator)

    def _build_objects_menu(self, menu) -> None:
        self.app.workspace_objects_menu = menu
        menu.addAction("Add current to Objects...", self.app.add_workspace_object)
        menu.addAction("Send current to Texture...", lambda: self.app.add_workspace_object(True))
        menu.addAction("Open saved in Texture...", self.app.choose_workspace_object)
