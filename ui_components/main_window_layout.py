import math
import os
import traceback
from importlib import metadata
from pathlib import Path

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QSpacerItem, QSplitter, QStackedWidget, QStyle, QVBoxLayout, QWidget,
)

from constants import (
    C_BG_PANEL,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    DISPLAY_MATERIAL_COLOR_BUTTON_HEIGHT,
    DISPLAY_MATERIAL_COLOR_BUTTON_WIDTH,
    DISPLAY_MESH_EDGES_BUTTON_HEIGHT,
    DISPLAY_MESH_EDGES_BUTTON_TEXT,
    DISPLAY_MESH_EDGES_BUTTON_TOOLTIP,
    DISPLAY_MESH_EDGES_BUTTON_WIDTH,
    MATERIAL_COLOR_DISPLAY_BUTTON_TOOLTIP,
    SECTION_CAP_BUTTON_TEXT,
)
from constants import (
    INPUT_PANEL_DEFAULT_WIDTH,
    INPUT_PANEL_MAX_WIDTH,
    INPUT_PANEL_MIN_WIDTH,
    INPUT_PANEL_RIGHT_MIN_WIDTH,
    INPUT_PANEL_SPLITTER_INITIAL_TOTAL_WIDTH,
    LEFT_PANEL_STACK_ACTION_GAP,
)
from services.model_service_constants import GENERATION_COMPLETED_STAGE
from services.printability_constants import (
    TRAP_ANALYSIS_BUTTON_TEXT,
    TRAP_ANALYSIS_BUTTON_TOOLTIP,
)
from localization import UI_LABELS
from resources import font_asset_path, image_asset_path
from .navigation import MAIN_TAB_HEIGHT, SUB_TABS_DISPLAY_CONTAINER_WIDTH
from .button_styles import (
    ButtonFamily,
    DISPLAY_CONTROL_FONT_SIZE,
    axis_button_style,
    display_control_group_style,
    display_toggle_button_style,
    header_button_style,
    set_button_family,
    vedo_button_style,
    view_tool_button_style,
)
from .button_factory import make_display_toggle_button, make_header_button, make_view_tool_button
from .scrolling_status_label import ScrollingStatusLabel
from .render_camera_constants import CAMERA_VIEW_BUTTON_NAMES
from .scalar_bar_title_editor import ScalarBarTitleEditFilter
from .sticky_actions_bar import build_sticky_actions_bar
from .status_message_dialog import show_status_message
from .status_message_dialog_constants import STATUS_MESSAGE_BUTTON_TOOLTIP

RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME = "rightToolbarControls"
RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 6
RIGHT_TOOLBAR_SCROLL_OBJECT_NAME = "rightToolbarScroll"


def _right_toolbar_background_style() -> str:
    return (
        f"QScrollArea#{RIGHT_TOOLBAR_SCROLL_OBJECT_NAME} {{ "
        f"background: {C_BG_PANEL}; border: none; "
        "}"
        f"QScrollArea#{RIGHT_TOOLBAR_SCROLL_OBJECT_NAME} > QWidget {{ "
        f"background: {C_BG_PANEL}; "
        "}"
        f"QWidget#{RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME} {{ "
        f"background: {C_BG_PANEL}; "
        "}"
    )


class _ClickableGroupBox(QGroupBox):
    def __init__(self, title: str, title_callback, parent=None):
        super().__init__(title, parent)
        self._title_callback = title_callback
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 20:
            self._title_callback(self.mapToGlobal(event.position().toPoint()))
            event.accept()
            return
        super().mousePressEvent(event)


class _GothicHeaderFrame(QFrame):
    _background_tile: QPixmap | None = None

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(2, 2, -2, -2)
        painter.setClipRect(rect)
        has_image = self._draw_background_tile(painter, rect)
        if not has_image:
            self._draw_arcade_band(painter, rect, top=True)
            self._draw_arcade_band(painter, rect, top=False)
            self._draw_eastern_lattice(painter, rect)
        painter.end()

    @classmethod
    def _load_background_tile(cls) -> QPixmap:
        if cls._background_tile is None:
            image_path = image_asset_path("Background1.jpg")
            source = QPixmap(str(image_path))
            if source.isNull():
                cls._background_tile = QPixmap()
            else:
                cls._background_tile = source.scaledToHeight(
                    170,
                    Qt.TransformationMode.SmoothTransformation,
                )
        return cls._background_tile

    def _draw_background_tile(self, painter: QPainter, rect) -> bool:
        tile = self._load_background_tile()
        if tile.isNull():
            return False
        painter.save()
        painter.setOpacity(0.28)
        painter.drawTiledPixmap(rect, tile, QPointF(0, 0).toPoint())
        painter.setOpacity(1.0)
        painter.fillRect(rect, QColor(12, 48, 72, 78))
        painter.restore()
        return True

    @staticmethod
    def _draw_arcade_band(painter: QPainter, rect, top: bool) -> None:
        span = 40
        half = span / 2
        if top:
            base_y = rect.top() + 22
            apex_y = rect.top() + 5
            inner_base_y = rect.top() + 19
            inner_apex_y = rect.top() + 11
        else:
            base_y = rect.bottom() - 22
            apex_y = rect.bottom() - 5
            inner_base_y = rect.bottom() - 19
            inner_apex_y = rect.bottom() - 11

        painter.setPen(QPen(QColor(228, 199, 125, 42), 1.0))
        start_x = rect.left() - span
        end_x = rect.right() + span
        x = start_x
        while x < end_x:
            arch = QPainterPath()
            arch.moveTo(QPointF(x, base_y))
            arch.quadTo(QPointF(x + half, apex_y), QPointF(x + span, base_y))
            painter.drawPath(arch)

            inner = QPainterPath()
            inner.moveTo(QPointF(x + 7, inner_base_y))
            inner.quadTo(QPointF(x + half, inner_apex_y), QPointF(x + span - 5, inner_base_y))
            painter.drawPath(inner)
            painter.drawLine(QPointF(x + half, base_y), QPointF(x + half, apex_y + 3))
            x += span

    @staticmethod
    def _draw_eastern_lattice(painter: QPainter, rect) -> None:
        painter.setPen(QPen(QColor(238, 215, 151, 28), 0.9))
        step = 30
        top = rect.top() + 10
        bottom = rect.bottom() - 10
        x = rect.left()
        while x <= rect.right() + step:
            painter.drawLine(QPointF(x, top), QPointF(x + step, bottom))
            painter.drawLine(QPointF(x + step, top), QPointF(x, bottom))
            x += step


class _CameraViewButton(QPushButton):
    def __init__(self, owner, view_name: str):
        super().__init__(view_name)
        self._owner = owner
        self._view_name = view_name
        if view_name in {"Front", "R-Side", "Top"}:
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(self._show_default_menu)

    def _show_default_menu(self, pos) -> None:
        self._owner.show_camera_default_menu(self._view_name, self, pos)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._view_name in {"Front", "R-Side", "Top"} and event.button() == Qt.MouseButton.RightButton:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self._view_name in {"Front", "R-Side", "Top"}:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().contextMenuEvent(event)


def _fit_group_box_to_contents(group: QGroupBox) -> None:
    """Keep a toolbar group at its content height."""
    group.ensurePolished()
    group.layout().activate()
    height = group.sizeHint().height()
    group.setMinimumHeight(height)
    group.setMaximumHeight(height)
    group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)


class MainWindowLayoutMixin:
    _gitterburg_title_font_family: str | None = None

    @classmethod
    def _title_font_family(cls) -> str:
        if cls._gitterburg_title_font_family is not None:
            return cls._gitterburg_title_font_family
        font_id = QFontDatabase.addApplicationFont(str(font_asset_path("BLKCHCRY.TTF")))
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        cls._gitterburg_title_font_family = families[0] if families else "Segoe UI"
        return cls._gitterburg_title_font_family

    def _fit_right_toolbar_groups_to_contents(self) -> None:
        for group in (self.view_group, self.axes_group, self.display_group):
            _fit_group_box_to_contents(group)

    def _initialize_preview_viewport(self) -> None:
        if getattr(self, "preview_vtk_widget", None) is not None:
            return

        try:
            self.preview_loading_label.show()
            import vedo
            import vtk
            from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

            self._ensure_vedo_version_string(vedo)
            self.preview_vtk_widget = QVTKRenderWindowInteractor(self.preview_container)
            self._scalar_bar_title_edit_filter = ScalarBarTitleEditFilter(self)
            self.preview_vtk_widget.installEventFilter(self._scalar_bar_title_edit_filter)
            self.plotter = vedo.Plotter(qt_widget=self.preview_vtk_widget, bg="white", interactive=False)
            self.preview_layout.addWidget(self.preview_vtk_widget, 0, 0)

            try:
                self._scale_bar = vtk.vtkLegendScaleActor()
                self._scale_bar.RightAxisVisibilityOff()
                self._scale_bar.TopAxisVisibilityOff()
                self._scale_bar.LeftAxisVisibilityOff()
                self._scale_bar.BottomAxisVisibilityOn()
                self._scale_bar.SetLabelFormat("%.0f mm")
                for _axis in (self._scale_bar.GetBottomAxis(),):
                    _axis.GetLabelTextProperty().SetColor(0.3, 0.3, 0.3)
                    _axis.GetLabelTextProperty().SetFontSize(10)
                    _axis.GetProperty().SetColor(0.3, 0.3, 0.3)
                self.plotter.renderer.AddActor(self._scale_bar)
            except Exception:
                self._scale_bar = None

            self.preview_interactor = self.preview_vtk_widget.GetRenderWindow().GetInteractor()
            self.preview_interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())

            self.corner_axes_actor = vtk.vtkAxesActor()
            self.corner_axes_actor.SetTotalLength(1.55, 1.55, 1.55)
            self.corner_axes_actor.SetCylinderRadius(0.032)
            self.corner_axes_actor.SetConeRadius(0.48)
            self.corner_axes_actor.SetSphereRadius(0.14)
            self.corner_axes_actor.SetNormalizedLabelPosition(1.18, 1.18, 1.18)
            self.corner_axes_actor.SetXAxisLabelText("X")
            self.corner_axes_actor.SetYAxisLabelText("Y")
            self.corner_axes_actor.SetZAxisLabelText("Z")
            self.orientation_widget = vtk.vtkOrientationMarkerWidget()
            self.orientation_widget.SetOrientationMarker(self.corner_axes_actor)
            self.orientation_widget.SetInteractor(self.preview_interactor)
            self.orientation_widget.SetViewport(0.0, 0.0, 0.23, 0.23)
            self.orientation_widget.SetEnabled(1)
            self.orientation_widget.InteractiveOff()

            self.preview_vtk_widget.lower()
            self.preview_image_label.raise_()
            self.preview_loading_label.hide()
        except Exception as exc:
            self._clear_failed_preview_viewport()
            self._write_preview_viewport_error(exc)
            self.preview_loading_label.setText(f"Viewport initialization failed.\n{type(exc).__name__}: {exc}")
            self.preview_loading_label.show()
            if hasattr(self, "status"):
                self.status.setText(f"Viewport init failed: {exc}")

    @staticmethod
    def _ensure_vedo_version_string(vedo_module) -> None:
        version = getattr(vedo_module, "__version__", None)
        if isinstance(version, str) and version:
            return
        try:
            version = metadata.version("vedo")
        except metadata.PackageNotFoundError:
            version = "0.0.0"
        vedo_module.__version__ = str(version or "0.0.0")

    def _write_preview_viewport_error(self, exc: Exception) -> None:
        try:
            diagnostics_dir = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gitterburg" / "diagnostics"
            diagnostics_dir.mkdir(parents=True, exist_ok=True)
            diagnostics_path = diagnostics_dir / "viewport_init_error.log"
            diagnostics_path.write_text(
                f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}",
                encoding="utf-8",
            )
        except Exception:
            pass

    def _clear_failed_preview_viewport(self) -> None:
        widget = getattr(self, "preview_vtk_widget", None)
        if widget is not None:
            self.preview_layout.removeWidget(widget)
            widget.deleteLater()
        self.preview_vtk_widget = None
        self.plotter = None
        self.preview_interactor = None
        self.orientation_widget = None
        self._scale_bar = None

    def _apply_display_group_style(self) -> None:
        self.display_group.setStyleSheet(display_control_group_style())

    @staticmethod
    def _modern_side_button_style(primary: bool = False) -> str:
        if primary:
            return (
                "QPushButton { background: #EEECE4; color: #4F5645; font-weight: 400; "
                "border-radius: 8px; border: 1px solid #D7D3C4; padding: 0px; font-size: 10px; }"
                "QPushButton:hover { background: #E4E0D2; color: #43493A; border: 1px solid #B9B39F; }"
                "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
                "QPushButton:pressed { background: #5C634D; color: #F8FAF6; border: 1px solid #4D5440; }"
                "QPushButton:disabled { background: #F3F1EA; color: #AAA695; border: 1px solid #E1DED2; }"
            )
        return (
            "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 400; "
            "border-radius: 8px; border: 1px solid #CBD5E1; padding: 0px; font-size: 10px; }"
            "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
            "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
            "QPushButton:pressed { background: #EEF2F7; border: 1px solid #64748B; }"
            "QPushButton:disabled { background: #EAEFF5; color: #94A3B8; border: 1px solid #D6DEE8; }"
        )

    @staticmethod
    def _modern_view_button_style(accent: bool = False) -> str:
        return view_tool_button_style(accent)

    @staticmethod
    def _sub_tabs_display_button_style(active: bool = False) -> str:
        return display_toggle_button_style(active)

    def _mark_sub_tabs_display_button(self, button: QPushButton) -> None:
        button.setProperty("_gitterburg_sub_tabs_display_button", True)
        set_button_family(button, ButtonFamily.DISPLAY_TOGGLE)
        button.setFixedHeight(25)

    def _make_display_mesh_edges_button(self) -> QPushButton:
        active = bool(getattr(self, "surface_mesh_edges_enabled", True))
        button = make_display_toggle_button(
            DISPLAY_MESH_EDGES_BUTTON_TEXT,
            active=False,
            width=DISPLAY_MESH_EDGES_BUTTON_WIDTH,
            height=DISPLAY_MESH_EDGES_BUTTON_HEIGHT,
            checked_color=C_BTN_BLUE,
        )
        button.setCheckable(True)
        button.setChecked(active)
        button.setToolTip(DISPLAY_MESH_EDGES_BUTTON_TOOLTIP)
        self._register_surface_mesh_edge_button(button)
        button.toggled.connect(self.on_surface_mesh_edges_toggled)
        return button

    def _register_surface_mesh_edge_button(self, button: QPushButton) -> None:
        buttons = list(getattr(self, "surface_mesh_edge_buttons", []) or [])
        buttons.append(button)
        self.surface_mesh_edge_buttons = buttons
        self.sticky_mesh_edges_btn = button

    def build_header(self) -> None:
        self.header_frame = _GothicHeaderFrame()
        self.header_frame.setObjectName("PanelFrame")
        self.header_frame.setStyleSheet(
            "QFrame#PanelFrame { "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 #0E2A3B, stop:0.5 #14394C, stop:1 #0E2A3B); "
            "border: 2px solid #9B8141; border-radius: 8px; }"
        )
        layout = QHBoxLayout(self.header_frame)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(5)

        title_wrap = QVBoxLayout()
        title_wrap.setSpacing(1)
        title_row = QHBoxLayout()
        title_row.setSpacing(0)
        self.title_label = QLabel("Gitterburg")
        self.title_label.setStyleSheet(
            "color: #F7E9BC; background: rgba(12, 48, 72, 95); border-radius: 5px; "
            "font-size: 20px; font-weight: 700; letter-spacing: 0px;"
        )
        self.title_label.setFont(QFont(self._title_font_family(), 24))
        title_row.addWidget(self.title_label)
        title_row.addStretch()
        self.subtitle_label = QLabel(UI_LABELS["EN"]["app_subtitle"])
        self.subtitle_label.setStyleSheet(
            "color: #B7D3DF; background: rgba(12, 48, 72, 70); border-radius: 4px; "
            "font-size: 12px;"
        )
        self.imported_geometry_label = QLabel("")
        self.imported_geometry_label.setStyleSheet("color: #D8E7CB; font-size: 11px; padding-top: 2px;")
        self.imported_geometry_label.hide()
        title_wrap.addLayout(title_row)
        title_wrap.addWidget(self.subtitle_label)
        title_wrap.addWidget(self.imported_geometry_label)
        layout.addLayout(title_wrap)
        layout.addStretch()
        self.btn_open_project = self._make_header_button("Open", C_BTN_BLUE, 88)
        self.btn_open_project.clicked.connect(self.open_project)
        self.btn_save_project = self._make_header_button("Save", C_BTN_BEIGE, 88)
        self.btn_save_project.clicked.connect(self.save_project)
        self.btn_upload_geometry = self._make_header_button("Upload", C_BTN_GREEN, 88)
        self.btn_upload_geometry.clicked.connect(self.upload_custom_geometry)
        self.btn_clear_geometry = self._make_header_button("Clear", C_BTN_RED, 88)
        self.btn_clear_geometry.clicked.connect(self.clear_imported_geometry)
        self.btn_en = self._make_header_button("EN", C_BTN_GREEN, 62)
        self.btn_en.clicked.connect(lambda: self.set_language("EN"))
        self.btn_tr = self._make_header_button("TR", C_BTN_BEIGE, 62)
        self.btn_tr.clicked.connect(lambda: self.set_language("TR"))
        self.btn_region_designer = self._make_header_button("Regions", C_BTN_BLUE, 90)
        self.btn_region_designer.clicked.connect(self.open_region_designer)
        self.btn_settings = self._make_header_button("", C_BTN_BEIGE, MAIN_TAB_HEIGHT)
        self.btn_settings.setToolTip("Settings")
        self.btn_settings.setIcon(self._settings_button_icon())
        self.btn_settings.setIconSize(QSize(22, 22))
        self.btn_settings.clicked.connect(self.open_theme_dialog)
        self.btn_academics = self._make_header_button("Science", C_BTN_GREEN, 104)
        self.btn_academics.clicked.connect(self.show_academics)
        self.btn_about = self._make_header_button("About", C_BTN_BLUE, 92)
        self.btn_about.clicked.connect(self.show_about)

        layout.addWidget(self.btn_about)
        layout.addWidget(self.btn_academics)
        layout.addWidget(self.btn_en)
        layout.addWidget(self.btn_tr)
        self.main_layout.addWidget(self.header_frame)

    def _make_header_button(self, text: str, color: str, width: int) -> QPushButton:
        return make_header_button(text, color, width, height=MAIN_TAB_HEIGHT)

    @staticmethod
    def _settings_button_icon() -> QIcon:
        size = 24
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(size / 2, size / 2)
        pen = QPen(QColor("#FFFFFF"), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for index in range(8):
            angle = math.radians(index * 45)
            inner = QPointF(center.x() + math.cos(angle) * 7, center.y() + math.sin(angle) * 7)
            outer = QPointF(center.x() + math.cos(angle) * 10, center.y() + math.sin(angle) * 10)
            painter.drawLine(inner, outer)
        painter.drawEllipse(center, 7, 7)
        painter.drawEllipse(center, 2.2, 2.2)
        painter.end()
        return QIcon(pixmap)

    @staticmethod
    def _header_button_style(color: str, font_size: int | str = 14, font_weight: int = 400) -> str:
        return header_button_style(color, font_size, font_weight)

    def build_tabs(self) -> None:
        self.main_layout.addWidget(self.navigation_builder.build_main_tabs())
        self.main_layout.addWidget(self.navigation_builder.build_sub_tabs())

    def build_content(self) -> None:
        self.content_layout = QHBoxLayout()
        self.content_layout.setSpacing(8)
        self.content_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setHandleWidth(8)
        self.content_splitter.setStyleSheet(
            "QSplitter::handle { background: #C2D2DD; border-radius: 3px; }"
        )
        self.build_left_panel()
        self.build_right_panel()
        self.content_splitter.addWidget(self.left_panel)
        self.content_splitter.addWidget(self.right_panel)
        self.content_splitter.setStretchFactor(0, 0)
        self.content_splitter.setStretchFactor(1, 1)
        self.input_panel_width_px = INPUT_PANEL_DEFAULT_WIDTH
        self.content_splitter.setSizes(
            [self.input_panel_width_px, max(INPUT_PANEL_RIGHT_MIN_WIDTH, INPUT_PANEL_SPLITTER_INITIAL_TOTAL_WIDTH - self.input_panel_width_px)]
        )
        self.content_splitter.splitterMoved.connect(self._on_content_splitter_moved)
        self.content_layout.addWidget(self.content_splitter)
        self.main_layout.addLayout(self.content_layout, stretch=1)

    def build_left_panel(self) -> None:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setMaximumWidth(INPUT_PANEL_MAX_WIDTH)
        panel.setMinimumWidth(INPUT_PANEL_MIN_WIDTH)
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.stacked_widget = QStackedWidget()
        self.page_index_by_mode = {}
        self._created_mode_pages = set()
        for mode in self.all_modes:
            self.page_index_by_mode[mode] = self.stacked_widget.count()
            self.stacked_widget.addWidget(QWidget())
        layout.addWidget(self.stacked_widget, 0)
        self.left_panel_content_spacer = QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        layout.addItem(self.left_panel_content_spacer)
        build_sticky_actions_bar(self, layout)

        self.left_panel_default_width = INPUT_PANEL_DEFAULT_WIDTH
        self.left_panel = panel

    def _ensure_mode_page(self, mode: str) -> None:
        if mode in getattr(self, "_created_mode_pages", set()):
            return
        index = self.page_index_by_mode.get(mode)
        if index is None:
            return
        old_widget = self.stacked_widget.widget(index)
        previous_input_keys = set(self.inputs)
        page = self.page_builder.create_mode_page(mode)
        self.stacked_widget.removeWidget(old_widget)
        old_widget.deleteLater()
        self.stacked_widget.insertWidget(index, page)
        self.stacked_widget.setCurrentIndex(index)
        page.setGeometry(self.stacked_widget.contentsRect())
        page.updateGeometry()
        self.stacked_widget.updateGeometry()
        self._created_mode_pages.add(mode)
        new_input_keys = set(self.inputs) - previous_input_keys

        if hasattr(self, "_apply_pending_left_panel_state_for_mode"):
            self._apply_pending_left_panel_state_for_mode(mode, new_input_keys)
        if hasattr(self, "_bind_left_panel_state_save_for_mode"):
            self._bind_left_panel_state_save_for_mode(mode, new_input_keys)

        self._sync_left_panel_stack_height()
        mesh_row = self.input_meta.get(f"{mode}_mesh", {}).get("row")
        if mesh_row is not None:
            mesh_row.hide()

    def _sync_left_panel_stack_height(self) -> None:
        page = self.stacked_widget.currentWidget()
        if page is None or not hasattr(self, "sticky_actions_group"):
            return
        content_height = self._mode_page_content_height(page)
        available_height = max(
            0,
            self.left_panel.height() - self._visible_sticky_actions_height() - LEFT_PANEL_STACK_ACTION_GAP,
        )
        target_height = self._target_stack_height(content_height, available_height)
        self.stacked_widget.setMinimumHeight(target_height)
        self.stacked_widget.setMaximumHeight(target_height)
        page.setMinimumHeight(target_height)
        page.setMaximumHeight(target_height)
        page.setGeometry(self.stacked_widget.contentsRect())

    def _target_stack_height(self, content_height: int, available_height: int) -> int:
        if getattr(self, "current_mode", "") == "FDM" and available_height:
            return available_height
        return min(content_height, available_height) if available_height else content_height

    def _visible_sticky_actions_height(self) -> int:
        if not self.sticky_actions_group.isVisible():
            return 0
        return self.sticky_actions_group.sizeHint().height()

    def _sync_left_panel_content_spacer(self) -> None:
        spacer = getattr(self, "left_panel_content_spacer", None)
        if spacer is None:
            return
        policy = QSizePolicy.Policy.Fixed if getattr(self, "current_mode", "") == "FDM" else QSizePolicy.Policy.Expanding
        spacer.changeSize(0, 0, QSizePolicy.Policy.Minimum, policy)
        self.left_panel.layout().invalidate()

    @staticmethod
    def _mode_page_content_height(page: QWidget) -> int:
        content = page.widget() if hasattr(page, "widget") else None
        if content is not None:
            content_layout = content.layout()
            if content_layout is not None:
                return content_layout.sizeHint().height()
            return content.sizeHint().height()
        return page.sizeHint().height()

    def build_right_panel(self) -> None:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setMinimumWidth(480)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(5)

        viewer_row = QHBoxLayout()
        viewer_row.setSpacing(5)
        viewer_row.setContentsMargins(0, 0, 0, 0)

        self.preview_container = QWidget(panel)
        self.preview_layout = QGridLayout(self.preview_container)
        self.preview_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_layout.setSpacing(0)
        self.preview_vtk_widget = None
        self.plotter = None
        self.preview_interactor = None
        self.orientation_widget = None
        self._scale_bar = None

        self.preview_loading_label = QLabel("Preparing 3D preview...", self.preview_container)
        self.preview_loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_loading_label.setStyleSheet(
            "background: #F7F4EC; border: 1px solid #D6D0C0; border-radius: 8px; "
            "padding: 10px; color: #4A5670; font-weight: 600;"
        )
        self.preview_layout.addWidget(self.preview_loading_label, 0, 0)
        self.preview_loading_label.hide()
        self.export_btn = QPushButton("Export", self.preview_container)
        self.export_btn.setParent(None)
        self.export_btn.setFixedSize(74, 28)
        self.export_btn.setStyleSheet(self._header_button_style(C_BTN_BLUE, font_size=DISPLAY_CONTROL_FONT_SIZE, font_weight=400))
        self.export_btn.clicked.connect(self.open_export_dialog)

        self.preview_image_label = QLabel(self.preview_container)
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setStyleSheet(
            "background: #F7F4EC; border: 1px solid #D6D0C0; border-radius: 8px; padding: 6px;"
        )
        self.preview_image_label.setScaledContents(True)
        self.preview_image_label.hide()
        self.preview_layout.addWidget(self.preview_image_label, 0, 0)

        self.viewport_view_buttons = {}

        self.sub_tabs_display_container = QWidget()
        self.sub_tabs_display_container.setFixedWidth(SUB_TABS_DISPLAY_CONTAINER_WIDTH)
        self.sub_tabs_display_container.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        sub_tabs_display_layout = QHBoxLayout(self.sub_tabs_display_container)
        sub_tabs_display_layout.setContentsMargins(0, 0, 0, 0)
        sub_tabs_display_layout.setSpacing(4)
        self.gradient_button = make_view_tool_button(UI_LABELS["EN"]["gradient_button"], width=75)
        self.gradient_button.setEnabled(False)
        self.gradient_button.clicked.connect(self.toggle_gradient_overlay)
        self.gradient_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.gradient_button.customContextMenuRequested.connect(
            lambda pos, b=self.gradient_button: self._show_scalar_palette_menu(b.mapToGlobal(pos))
        )
        self.csa_button = make_view_tool_button("CSA", width=75)
        self.csa_button.setEnabled(False)
        self.csa_button.clicked.connect(self.toggle_csa_overlay)
        self.csa_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.csa_button.customContextMenuRequested.connect(
            lambda pos, b=self.csa_button: self._show_scalar_palette_menu(b.mapToGlobal(pos))
        )
        self.field_view_button = make_view_tool_button("Field", width=75)
        self.field_view_button.setEnabled(False)
        self.field_view_button.clicked.connect(self.toggle_field_view_overlay)
        self.field_view_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.field_view_button.customContextMenuRequested.connect(
            lambda pos, b=self.field_view_button: self._show_scalar_palette_menu(b.mapToGlobal(pos))
        )
        self.material_color_button = QPushButton(UI_LABELS["EN"]["color"])
        self.material_color_button.setFixedSize(
            DISPLAY_MATERIAL_COLOR_BUTTON_WIDTH,
            DISPLAY_MATERIAL_COLOR_BUTTON_HEIGHT,
        )
        set_button_family(self.material_color_button, ButtonFamily.DISPLAY_TOGGLE)
        self.material_color_button.setToolTip(MATERIAL_COLOR_DISPLAY_BUTTON_TOOLTIP)
        self.material_color_button.clicked.connect(self.open_appearance_dialog)
        self._sync_material_color_controls()
        self.display_mesh_edges_button = self._make_display_mesh_edges_button()
        # --- Display toggles ---
        self.subd_button = make_display_toggle_button("SubD", checked_color=C_BTN_GREEN)
        self.subd_button.setCheckable(True)
        self._mark_sub_tabs_display_button(self.subd_button)
        self.subd_button.toggled.connect(self.on_subd_toggled)
        self.section_cap_button = make_display_toggle_button(SECTION_CAP_BUTTON_TEXT, checked_color=C_BTN_GREEN)
        self.section_cap_button.setCheckable(True)
        self.section_cap_button.setChecked(bool(getattr(self, "section_cap_enabled", False)))
        self._mark_sub_tabs_display_button(self.section_cap_button)
        self.section_cap_button.toggled.connect(self._on_section_cap_toggle_changed)
        display_toggle_row = QWidget()
        display_toggle_row.setFixedSize(140, 25)
        display_toggle_row_layout = QHBoxLayout(display_toggle_row)
        display_toggle_row_layout.setContentsMargins(0, 0, 0, 0)
        display_toggle_row_layout.setSpacing(4)
        display_toggle_row_layout.addWidget(self.subd_button)
        display_toggle_row_layout.addWidget(self.section_cap_button)
        sub_tabs_display_layout.addWidget(display_toggle_row, 0, Qt.AlignmentFlag.AlignRight)
        self.section_button = make_view_tool_button("Section", width=75)
        self.section_button.clicked.connect(self._on_section_button_toggled)
        self.trap_analysis_button = make_view_tool_button(TRAP_ANALYSIS_BUTTON_TEXT, width=75)
        self.trap_analysis_button.setToolTip(TRAP_ANALYSIS_BUTTON_TOOLTIP)
        self.trap_analysis_button.clicked.connect(self.run_trap_analysis)
        cam_col = QVBoxLayout()
        cam_col.setSpacing(5)
        cam_col.setContentsMargins(0, 0, 0, 0)

        self.view_group = QGroupBox("View")
        self.view_group.setStyleSheet(display_control_group_style())
        view_group_layout = QVBoxLayout(self.view_group)
        view_group_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)
        view_group_layout.setSpacing(3)
        view_group_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        rotate_wrap = QWidget()
        rotate_wrap.setFixedWidth(65)
        rotate_row = QHBoxLayout(rotate_wrap)
        rotate_row.setContentsMargins(0, 0, 0, 0)
        rotate_row.setSpacing(3)
        self.view_rotate_minus_btn = QPushButton("←")
        self.view_rotate_plus_btn = QPushButton("→")
        for btn, angle, tooltip in (
            (self.view_rotate_minus_btn, 90, "Rotate view left"),
            (self.view_rotate_plus_btn, -90, "Rotate view right"),
        ):
            btn.setFixedSize(30, 25)
            btn.setToolTip(tooltip)
            btn.setStyleSheet(
                self._modern_view_button_style()
                + f"QPushButton {{ font-size: {DISPLAY_CONTROL_FONT_SIZE}; font-weight: 900; padding: 0px; }}"
            )
            btn.clicked.connect(lambda _checked=False, a=angle: self.rotate_camera_roll(a))
            rotate_row.addWidget(btn)
        view_group_layout.addWidget(rotate_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.view_buttons = {}
        for name in CAMERA_VIEW_BUTTON_NAMES:
            btn = _CameraViewButton(self, name)
            btn.setCheckable(True)
            btn.setFixedSize(65, 30)
            btn.setStyleSheet(self._modern_view_button_style())
            btn.clicked.connect(lambda _, v=name: self.set_camera_view(v))
            self.view_buttons[name] = btn
            view_group_layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.axes_group = QGroupBox("Axes")
        self.axes_group.setStyleSheet(display_control_group_style())
        axes_layout = QGridLayout(self.axes_group)
        axes_layout.setContentsMargins(5, 11, 5, 8)
        axes_layout.setSpacing(3)
        self.axis_view_buttons = {}
        for row, (name, opposite_name) in enumerate([("X", "X'"), ("Y", "Y'"), ("Z", "Z'")]):
            for column, axis_name in enumerate([name, opposite_name]):
                btn = QPushButton(axis_name)
                btn.setCheckable(True)
                btn.setFixedSize(30, 25)
                set_button_family(btn, ButtonFamily.AXIS)
                btn.setStyleSheet(axis_button_style(checked=False, radius=8, font_weight=400))
                btn.clicked.connect(lambda _, v=axis_name: self.set_camera_view(v))
                self.axis_view_buttons[axis_name] = btn
                axes_layout.addWidget(btn, row, column)
        _fit_group_box_to_contents(self.axes_group)

        _divider = QFrame()
        _divider.setFrameShape(QFrame.Shape.HLine)
        _divider.setFixedWidth(65)
        _divider.setStyleSheet("color: #D8E0EA; margin: 2px 4px;")
        view_group_layout.addWidget(_divider, alignment=Qt.AlignmentFlag.AlignHCenter)

        for label, slot, bg, hover in [
            ("Vedo", self.show_vedo, "#7A4020", "#9A5030"),
        ]:
            btn = QPushButton(label)
            btn.setFixedSize(65, 25)
            btn.setStyleSheet(vedo_button_style())
            btn.clicked.connect(slot)
            view_group_layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        _fit_group_box_to_contents(self.view_group)

        self.display_group = _ClickableGroupBox(
            "Display >",
            lambda global_pos: self._show_display_scalar_settings_menu(global_pos),
        )
        self._apply_display_group_style()
        display_layout = QVBoxLayout(self.display_group)
        display_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)
        display_layout.setSpacing(3)
        gradient_field_group = QWidget()
        gradient_field_layout = QVBoxLayout(gradient_field_group)
        gradient_field_layout.setContentsMargins(0, 0, 0, 0)
        gradient_field_layout.setSpacing(3)
        material_color_group = QWidget()
        material_color_group_layout = QVBoxLayout(material_color_group)
        material_color_group_layout.setContentsMargins(0, 0, 0, 0)
        material_color_group_layout.setSpacing(3)
        material_color_group_layout.addWidget(self.material_color_button, alignment=Qt.AlignmentFlag.AlignCenter)
        material_color_group_layout.addWidget(self.display_mesh_edges_button, alignment=Qt.AlignmentFlag.AlignCenter)
        gradient_field_layout.addWidget(material_color_group, alignment=Qt.AlignmentFlag.AlignCenter)
        gradient_field_layout.addWidget(self.gradient_button, alignment=Qt.AlignmentFlag.AlignCenter)
        gradient_field_layout.addWidget(self.csa_button, alignment=Qt.AlignmentFlag.AlignCenter)
        gradient_field_layout.addWidget(self.field_view_button, alignment=Qt.AlignmentFlag.AlignCenter)
        display_layout.addWidget(gradient_field_group, alignment=Qt.AlignmentFlag.AlignCenter)
        display_layout.addWidget(self.trap_analysis_button, alignment=Qt.AlignmentFlag.AlignCenter)
        display_layout.addWidget(self.section_button, alignment=Qt.AlignmentFlag.AlignCenter)
        _fit_group_box_to_contents(self.display_group)
        viewer_row.addWidget(self.preview_container, stretch=1)
        cam_col.addWidget(self.export_btn, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.view_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.axes_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.display_group, alignment=Qt.AlignmentFlag.AlignTop)
        QTimer.singleShot(0, self._fit_right_toolbar_groups_to_contents)
        cam_col.addStretch(1)
        cam_controls = QWidget()
        cam_controls.setObjectName(RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME)
        cam_controls.setLayout(cam_col)
        cam_controls.setMinimumWidth(cam_controls.sizeHint().width())
        cam_scroll = QScrollArea()
        cam_scroll.setObjectName(RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)
        cam_scroll.setFrameShape(QFrame.Shape.NoFrame)
        cam_scroll.setWidgetResizable(True)
        cam_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cam_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        cam_scroll.setStyleSheet(_right_toolbar_background_style())
        cam_scroll.setWidget(cam_controls)
        cam_scroll.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        cam_scroll.setFixedWidth(cam_controls.sizeHint().width() + cam_scroll.verticalScrollBar().sizeHint().width())
        viewer_row.addWidget(cam_scroll)
        outer.addLayout(viewer_row, stretch=1)

        self.preview_hint = QLabel(UI_LABELS["EN"]["view_empty"])
        self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_hint.setStyleSheet(
            "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
            "padding: 9px; border-radius: 8px; color: #4A5670;"
        )
        outer.addWidget(self.preview_hint)

        self._build_appearance_dialog()
        self._build_theme_dialog()
        self.right_panel = panel

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._schedule_layout_repaint()

    def _schedule_layout_repaint(self) -> None:
        timer = getattr(self, "_layout_repaint_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(45)
            timer.timeout.connect(self._force_layout_repaint)
            self._layout_repaint_timer = timer
        timer.start()

    def _force_layout_repaint(self) -> None:
        if hasattr(self, "_sync_left_panel_stack_height"):
            self._sync_left_panel_stack_height()
        layout = getattr(getattr(self, "left_panel", None), "layout", lambda: None)()
        if layout is not None:
            layout.activate()
        for widget in (
            self.centralWidget(),
            getattr(self, "header_frame", None),
            getattr(self, "main_tabs_frame", None),
            getattr(self, "sub_tabs_frame", None),
            getattr(self, "content_splitter", None),
            getattr(self, "left_panel", None),
            getattr(self, "right_panel", None),
        ):
            if widget is not None:
                widget.update()
                widget.repaint()
        preview = getattr(self, "preview_vtk_widget", None)
        if preview is not None:
            try:
                preview.GetRenderWindow().Render()
            except Exception:
                pass
            preview.update()

    def build_status_bar(self) -> None:
        frame = QFrame()
        frame.setObjectName("PanelFrame")
        frame.setStyleSheet(
            "QFrame#PanelFrame { "
            "background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            "stop:0 #E2C86C, stop:1 #CCB050); "
            "border: 1px solid #B89A40; border-radius: 8px; }"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 5, 14, 5)
        self.status = ScrollingStatusLabel(self.tr("ready"))
        self.status.setTextStyleSheet("font-weight: 600; color: #261E08; font-size: 12px;")
        self.status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse |
            Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.status.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.status.setCursor(Qt.CursorShape.IBeamCursor)

        self.spinner = QProgressBar()
        self.spinner.setRange(0, 100)
        self.spinner.setValue(0)
        self.spinner.setFixedSize(120, 16)
        self.spinner.setTextVisible(True)
        self.spinner.setFormat("%p%")
        self.spinner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spinner.setStyleSheet(
            "QProgressBar { border: 1px solid #7FA67A; border-radius: 6px; background: rgba(255,255,255,0.6); color: #2B4721; font-weight: 800; font-size: 11px; }"
            "QProgressBar::chunk { background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #93C47D, stop:1 #A9D18E); border-radius: 5px; }"
        )
        self.spinner.hide()
        self.status_message_button = QPushButton("")
        self.status_message_button.setFixedSize(30, 25)
        self.status_message_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation))
        self.status_message_button.setIconSize(QSize(16, 16))
        self.status_message_button.setToolTip(STATUS_MESSAGE_BUTTON_TOOLTIP)
        self.status_message_button.setStyleSheet(
            "QPushButton { background: #F7F4E8; color: #261E08; border: 1px solid #9D8740; "
            "border-radius: 6px; padding: 0px; }"
            "QPushButton:hover { background: #FFF9DC; border: 1px solid #6F5B1E; }"
        )
        self.status_message_button.clicked.connect(self._show_status_message)
        self.sound_button = QPushButton("")
        self.sound_button.setFixedSize(30, 25)
        self.sound_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaVolumeMuted))
        self.sound_button.setIconSize(QSize(16, 16))
        self.sound_button.setToolTip("Music off")
        self.sound_button.setStyleSheet(
            "QPushButton { background: #F7F4E8; color: #261E08; border: 1px solid #9D8740; "
            "border-radius: 6px; padding: 0px; font-size: 15px; font-weight: 800; }"
            "QPushButton:hover { background: #FFF9DC; border: 1px solid #6F5B1E; }"
            "QPushButton:checked { background: #3B5323; color: #FFFFFF; border: 1px solid #253715; }"
        )
        self.sound_button.setCheckable(True)
        self.sound_button.clicked.connect(self.toggle_music)

        self._progress_timer = QTimer(self)
        self._progress_timer.timeout.connect(self._simulate_progress)

        layout.addWidget(self.status, 1)
        layout.addWidget(self.spinner)
        layout.addWidget(self.status_message_button)
        layout.addWidget(self.sound_button)
        self.main_layout.addWidget(frame)

    def _show_status_message(self) -> None:
        show_status_message(self, self.status.text())

    def _simulate_progress(self):
        from services.model_service_fields import current_generation_stage
        val = self.spinner.value()
        if val < 95:
            # Gradually slow down as it approaches 95%
            step = max(1, (95 - val) // 10)
            self.spinner.setValue(val + step)
        stage = current_generation_stage()
        if stage and stage != GENERATION_COMPLETED_STAGE:
            self.status.setText(stage + "...")
