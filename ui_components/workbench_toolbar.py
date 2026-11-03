"""Classic Windows command bar for the main engineering workbench."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from services.application_edition_constants import PUBLIC_RELEASE_CAD_MAIN_TAB_ID
from services.application_edition_policy import is_main_tab_available
from .compact_button_tooltips import set_language_button_purpose
from .feature_workbench_constants import (
    VIEW_FIT_ZOOM_FACTOR,
    WORKBENCH_PROJECT_ICON_BUTTON_WIDTH,
    WORKBENCH_TOOLBAR_HEIGHT,
)
from .icon_button_constants import IconName
from .navigation_constants import MAIN_MODE_TAB_HEIGHT, MAIN_MODE_TAB_TOTAL_WIDTH
from .navigation_styles import main_tab_action_style
from .workbench_styles import workbench_stylesheet
from .sticky_actions_bar import build_output_button


class WorkbenchToolbar:
    """Build and connect the main command surface."""

    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> QFrame:
        """Build the menu and command bar."""
        self._build_menu_bar()
        frame = self._frame()
        layout = self._layout(frame)
        self._create_compatibility_labels()
        self._create_header_actions()
        self._add_project_actions(layout)
        self._add_main_navigation(layout)
        self._add_utility_actions(layout)
        return frame

    def _frame(self) -> QFrame:
        frame = QFrame()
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
        self.app.header_output_button = build_output_button(self.app, WORKBENCH_PROJECT_ICON_BUTTON_WIDTH)
        self.app.header_output_button.setProperty("headerOutput", True)
        self.app.header_objects_plus_button = self.app.build_workspace_objects_plus_button()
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
            self.app.header_output_button,
            self.app.header_objects_plus_button,
        )

    def _add_utility_actions(self, layout: QHBoxLayout) -> None:
        layout.addStretch(1)
        objects = self.app.build_workspace_objects_button()
        objects.setFixedSize(MAIN_MODE_TAB_TOTAL_WIDTH, MAIN_MODE_TAB_HEIGHT)
        objects.setProperty("_gitterburg_keep_button_size", True)
        objects.setStyleSheet(main_tab_action_style())
        layout.addWidget(objects)
        if self.app.btn_region_designer.isEnabled():
            layout.addWidget(self.app.btn_region_designer)
        layout.addWidget(self.app.btn_about)
        layout.addWidget(self.app.btn_settings)

    def _add_separator(self, layout: QHBoxLayout) -> None:
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(separator)

    def _fit_view(self) -> None:
        plotter = getattr(self.app, "plotter", None)
        if plotter is not None:
            plotter.reset_camera()
            plotter.camera.Zoom(VIEW_FIT_ZOOM_FACTOR)
            plotter.render()

    def _build_menu_bar(self) -> None:
        menu_bar = self.app.menuBar()
        menu_bar.clear()
        self._build_file_menu(menu_bar.addMenu("File"))
        self._build_edit_menu(menu_bar.addMenu("Edit"))
        self._build_view_menu(menu_bar.addMenu("View"))
        self._build_tools_menu(menu_bar.addMenu("Tools"))
        self._build_objects_menu(menu_bar.addMenu("Objects"))
        self._build_help_menu(menu_bar.addMenu("Help"))

    def _build_file_menu(self, menu) -> None:
        menu.addAction("New", self.app.clear_active_workspace)
        menu.addAction("Open...", self.app.open_project)
        menu.addAction("Save", self.app.save_project)
        menu.addAction("Import Geometry...", self.app.upload_custom_geometry)
        menu.addSeparator()
        menu.addAction("Exit", self.app.close)

    def _build_edit_menu(self, menu) -> None:
        undo = menu.addAction("Undo")
        redo = menu.addAction("Redo")
        undo.setEnabled(False)
        redo.setEnabled(False)

    def _build_view_menu(self, menu) -> None:
        menu.addAction("Fit", self._fit_view)
        menu.addAction("Isometric", lambda: self.app.set_camera_view("Iso"))
        menu.addAction("Top", lambda: self.app.set_camera_view("Top"))
        menu.addAction("Front", lambda: self.app.set_camera_view("Front"))

    def _build_tools_menu(self, menu) -> None:
        menu.addAction("Settings...", self.app.open_theme_dialog)
        if is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID):
            menu.addAction("Region Studio", self.app.open_region_studio)

    def _build_help_menu(self, menu) -> None:
        menu.addAction("Science", self.app.show_academics)
        menu.addAction("About", self.app.show_about)

    def _build_objects_menu(self, menu) -> None:
        self.app.workspace_objects_menu = menu
        menu.addAction("Add current to Objects...", self.app.add_workspace_object)
        menu.addAction("Send current to Texture...", lambda: self.app.add_workspace_object(True))
        menu.addAction("Open saved in Texture...", self.app.choose_workspace_object)
