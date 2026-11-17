
import logging
from PySide6.QtWidgets import QGroupBox, QScrollArea
from .button_styles import axis_button_style
from .compact_inspector import CompactInspector
from .compact_button_tooltips import set_axis_view_purpose
from .render_camera_constants import CAMERA_VIEW_BUTTON_ICONS, CAMERA_VIEW_BUTTON_LABELS, CAMERA_VIEW_BUTTON_NAMES, CAMERA_VIEW_CONTROL_WIDTH, CAMERA_VIEW_ICON_SIZE, CAMERA_VIEW_PAIR_SPACING, RENDER_VIEW_BUTTON_LABEL, RENDER_VIEW_BUTTON_TOOLTIP
from .right_toolbar_controls import CameraViewButton, ClickableGroupBox, RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN, RIGHT_TOOLBAR_SCROLL_OBJECT_NAME, fit_group_box_to_contents, right_toolbar_background_style
import traceback
from importlib import metadata

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QSplitter, QStackedWidget, QStyle, QVBoxLayout, QWidget,
)

from constants import (
    ACTION_BUTTON_HEIGHT,
    C_BTN_BLUE,
    C_BTN_RED,
    DISPLAY_MATERIAL_COLOR_BUTTON_HEIGHT,
    DISPLAY_MATERIAL_COLOR_BUTTON_WIDTH,
    DISPLAY_MESH_EDGES_BUTTON_HEIGHT,
    DISPLAY_MESH_EDGES_BUTTON_TEXT,
    DISPLAY_MESH_EDGES_BUTTON_TOOLTIP,
    DISPLAY_MESH_EDGES_BUTTON_WIDTH,
    MATERIAL_COLOR_DISPLAY_BUTTON_TOOLTIP,
    VIEWPORT_EXPORT_DIALOG_TITLE,
)
from constants import (
    INPUT_PANEL_DEFAULT_WIDTH,
    INPUT_PANEL_MAX_WIDTH,
    INPUT_PANEL_MIN_WIDTH,
    INPUT_PANEL_RIGHT_MIN_WIDTH,
    INPUT_PANEL_SPLITTER_INITIAL_TOTAL_WIDTH,
)
from services.app_data_paths import app_data_dir
from services.generation_progress import GenerationProgress
from services.generation_progress_parser import generation_stage_display_text, generation_stage_percent
from services.ui_performance_constants import (
    UI_STEP_MODE_PAGE_CREATED,
    UI_STEP_MODE_PAGE_INSTALLED,
    UI_STEP_MODE_PAGE_REUSED,
    UI_STEP_PAGE_LAYOUT_SYNCHRONIZED,
    UI_STEP_RESTORED_STATE_APPLIED,
    UI_STEP_STATE_BINDINGS_CREATED,
)
from services.ui_performance_log import record_ui_performance_step
from services.surface_interaction_constants import (
    SURFACE_SELECT_BUTTON_LABEL,
    SURFACE_SELECT_BUTTON_TOOLTIP,
)
from ui_components.main_window_generation_constants import (
    GENERATION_PROGRESS_BAR_HEIGHT,
    GENERATION_PROGRESS_BAR_WIDTH,
    GENERATION_PROGRESS_FORMAT,
)
from ui_components.main_window_startup_constants import LAYOUT_REFRESH_DELAY_MS
from localization import UI_LABELS
from resources import image_asset_path
from .button_styles import (
    ButtonFamily,
    DISPLAY_CONTROL_FONT_SIZE,
    display_control_group_style,
    display_toggle_button_style,
    header_button_style,
    set_button_family,
    view_tool_button_style,
)
from .button_factory import make_display_toggle_button, make_header_icon_button, make_view_tool_button
from .icon_button_constants import IconName, header_icon_purpose
from .scrolling_status_label import ScrollingStatusLabel
from .render_camera_constants import (
    CAMERA_VIEW_ACTION_ICON_SIZE,
    CAMERA_VIEW_BUTTON_HEIGHT,
    CAMERA_VIEW_PAIR_BUTTON_WIDTH,
    CURSOR_ZOOM_MIN_PARALLEL_SCALE,
    CURSOR_ZOOM_STEP_FACTOR,
    CURSOR_ZOOM_WHEEL_DELTA,
)
from .scalar_bar_interaction_filter import ScalarBarInteractionFilter
from .texture_actions_dock import register_texture_action_buttons
from .status_message_dialog import show_status_message
from .status_message_dialog_constants import STATUS_MESSAGE_BUTTON_TOOLTIP
from .status_notification_controller import StatusNotificationController
from .status_notification_model import StatusSeverity
from .status_product_information import format_status_product_information
from .viewport_cursor_zoom import ViewportCursorZoomController
from .command_bar_constants import INSPECTOR_DEFAULT_WIDTH
from .workbench_styles import workbench_stylesheet
from .feature_workbench import FeatureWorkbench
from .operation_progress_bar import OperationProgressBar
from .origin_reference_scene import OriginReferenceScene
from .preview_empty_state import preview_empty_state_text


logger = logging.getLogger(__name__)


class MainWindowLayoutMixin:
    def _fit_right_toolbar_groups_to_contents(self) -> None:
        for group in (self.view_group, self.axes_group, self.display_group):
            fit_group_box_to_contents(group)

    def _initialize_preview_viewport(self) -> None:
        if getattr(self, "preview_vtk_widget", None) is not None:
            return

        try:
            self.preview_loading_label.show()
            import vedo
            import vtk
            from .cursor_zoom_vtk_interactor import CursorZoomVTKInteractor

            self._ensure_vedo_version_string(vedo)
            zoom_controller = ViewportCursorZoomController(
                CURSOR_ZOOM_STEP_FACTOR,
                CURSOR_ZOOM_WHEEL_DELTA,
                CURSOR_ZOOM_MIN_PARALLEL_SCALE,
            )
            self.preview_vtk_widget = CursorZoomVTKInteractor(self.preview_container, zoom_controller)
            self._scalar_bar_interaction_filter = ScalarBarInteractionFilter(self)
            self.preview_vtk_widget.installEventFilter(self._scalar_bar_interaction_filter)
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

            render_window = self.preview_vtk_widget.GetRenderWindow()
            self.origin_reference_scene = OriginReferenceScene(vtk, self.plotter.renderer, render_window)
            self.origin_reference_scene.show()
            self.surface_interaction_controller = self.selection_controller_factory.create_surface(
                self.plotter,
                self.preview_interactor,
                self.origin_reference_scene.renderer,
                self._on_viewport_surface_changed,
            )
            self.preview_vtk_widget.bind_surface_controller(self.surface_interaction_controller)
            self.plotter.render()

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
            diagnostics_dir = app_data_dir() / "diagnostics"
            diagnostics_dir.mkdir(parents=True, exist_ok=True)
            diagnostics_path = diagnostics_dir / "viewport_init_error.log"
            diagnostics_path.write_text(
                f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}",
                encoding="utf-8",
            )
        except OSError:
            logger.warning('Failed to persist viewport initialization diagnostics', exc_info=True)
        except Exception:
            logger.warning('Unexpected viewport diagnostics failure', exc_info=True)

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
        self.origin_reference_scene = None
        self.surface_interaction_controller = None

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

    def _make_display_mesh_edges_button(self, register_as_sticky: bool = True) -> QPushButton:
        active = bool(getattr(self, "surface_mesh_edges_enabled", False))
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
        self._register_surface_mesh_edge_button(button, register_as_sticky)
        button.toggled.connect(self.on_surface_mesh_edges_toggled)
        return button

    def _register_surface_mesh_edge_button(self, button: QPushButton, register_as_sticky: bool = True) -> None:
        buttons = list(getattr(self, "surface_mesh_edge_buttons", []) or [])
        buttons.append(button)
        self.surface_mesh_edge_buttons = buttons
        if register_as_sticky:
            self.sticky_mesh_edges_btn = button

    def build_header(self) -> None:
        """Build the classic Windows menu and command toolbar."""
        self.navigation_builder.build_main_tabs()
        self.main_layout.addWidget(self.workbench_toolbar.build())
        self.mode_navigation_frame = self.navigation_builder.build_sub_navigation()
        self.main_layout.addWidget(self.mode_navigation_frame)

    def _make_header_icon_button(self, icon: IconName, color: str) -> QPushButton:
        """Build a shared icon-only header command."""
        purpose = header_icon_purpose(icon, getattr(self, "current_language", "EN"))
        return make_header_icon_button(icon, purpose, color)

    @staticmethod
    def _header_button_style(color: str, font_size: int | str = 14, font_weight: int = 400) -> str:
        return header_button_style(color, font_size, font_weight)

    def build_content(self) -> None:
        self.content_layout = QHBoxLayout()
        self.content_layout.setSpacing(8)
        self.content_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setHandleWidth(5)
        self.content_splitter.setStyleSheet(workbench_stylesheet())
        self.build_left_panel()
        self.build_right_panel()
        self.feature_workbench = FeatureWorkbench(self)
        self.workbench_panel = self.feature_workbench.panel
        self.content_splitter.addWidget(self.workbench_panel)
        self.content_splitter.addWidget(self.right_panel)
        self.content_splitter.setStretchFactor(0, 0)
        self.content_splitter.setStretchFactor(1, 1)
        self.input_panel_width_px = INSPECTOR_DEFAULT_WIDTH
        self.content_splitter.setSizes(
            [self.input_panel_width_px, max(INPUT_PANEL_RIGHT_MIN_WIDTH, INPUT_PANEL_SPLITTER_INITIAL_TOTAL_WIDTH - self.input_panel_width_px)]
        )
        self.content_splitter.splitterMoved.connect(self._on_content_splitter_moved)
        self.content_layout.addWidget(self.content_splitter)
        self.main_layout.addLayout(self.content_layout, stretch=1)
        self.main_layout.addWidget(self.feature_workbench.command_bar)
        controller = getattr(self, "chunked_generation", None)
        if controller is not None:
            controller.attach_to_command_bar(self.feature_workbench.command_bar.layout())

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
        self._grouped_inspectors = {}
        for mode in self.all_modes:
            self.page_index_by_mode[mode] = self.stacked_widget.count()
            self.stacked_widget.addWidget(QWidget())
        layout.addWidget(self.stacked_widget, 1)
        self.left_panel_default_width = INPUT_PANEL_DEFAULT_WIDTH
        self.left_panel = panel

    def _ensure_mode_page(self, mode: str) -> None:
        if mode in getattr(self, "_created_mode_pages", set()):
            record_ui_performance_step(UI_STEP_MODE_PAGE_REUSED)
            return
        index = self.page_index_by_mode.get(mode)
        if index is None:
            return
        page, new_input_keys = self._create_timed_mode_page(mode)
        self._install_mode_page(mode, index, page)
        self._bind_mode_page_state(mode, new_input_keys)
        self._finalize_mode_page_layout(mode)

    def _build_mode_page_incrementally(self, mode, on_done, prepared=None) -> None:
        from ui_components.gui_slices import GuiSlices

        GuiSlices(self, self._ensure_mode_page_steps(mode, prepared), on_done, self._background_error)

    def _ensure_mode_page_steps(self, mode, prepared=None):
        if mode in self._created_mode_pages:
            return
        previous_keys = set(self.inputs)
        self.page_builder._incremental_page_build = True
        try:
            page = yield from self.page_builder.mode_page_steps(mode, prepared)
        finally:
            self.page_builder._incremental_page_build = False
            self.page_builder._incremental_page_container = None
        page.setGeometry(self.stacked_widget.contentsRect())
        # Qt polishes descendants and propagates layout when the page is shown.
        # Activating every nested layout here repeatedly walks the same tree.
        page.ensurePolished()
        content = page.widget() if isinstance(page, QScrollArea) else page
        if content is not None and content.layout() is not None:
            content.layout().activate()
        yield
        index = self.page_index_by_mode[mode]
        self._install_mode_page(mode, index, page, select=False)
        yield
        self._bind_mode_page_state(mode, set(self.inputs) - previous_keys)
        yield
        self._finalize_mode_page_layout(mode)

    def _create_timed_mode_page(self, mode: str) -> tuple[QWidget, set[str]]:
        """Create one lazy mode page and report its construction time."""
        previous_input_keys = set(self.inputs)
        page = self.page_builder.create_mode_page(mode)
        record_ui_performance_step(UI_STEP_MODE_PAGE_CREATED)
        return page, set(self.inputs) - previous_input_keys

    def _install_mode_page(self, mode: str, index: int, page: QWidget, *, select=True) -> None:
        """Replace a lazy placeholder with its completed mode page."""
        if isinstance(page, QScrollArea):
            self._grouped_inspectors[mode] = CompactInspector(
                page, self.page_meta.get(mode, {}), self.current_language, mode,
            )
        old_widget = self.stacked_widget.widget(index)
        # Removing the active placeholder first would show another page and
        # lay out its entire tree before immediately hiding it again.
        replaced = self.stacked_widget.layout().replaceWidget(old_widget, page)
        assert replaced is not None
        old_widget.hide()
        old_widget.deleteLater()
        if select:
            self.stacked_widget.setCurrentIndex(index)
        page.setGeometry(self.stacked_widget.contentsRect())
        page.updateGeometry()
        self.stacked_widget.updateGeometry()
        self._created_mode_pages.add(mode)
        record_ui_performance_step(UI_STEP_MODE_PAGE_INSTALLED)

    def _bind_mode_page_state(self, mode: str, new_input_keys: set[str]) -> None:
        """Restore persisted values and attach future state-save bindings."""
        if hasattr(self, "_apply_pending_left_panel_state_for_mode"):
            self._apply_pending_left_panel_state_for_mode(mode, new_input_keys)
        record_ui_performance_step(UI_STEP_RESTORED_STATE_APPLIED)
        if hasattr(self, "_bind_left_panel_state_save_for_mode"):
            self._bind_left_panel_state_save_for_mode(mode, new_input_keys)
        record_ui_performance_step(UI_STEP_STATE_BINDINGS_CREATED)

    def _finalize_mode_page_layout(self, mode: str) -> None:
        """Synchronize the left-panel geometry for a newly created page."""
        self._sync_left_panel_stack_height()
        mesh_row = self.input_meta.get(f"{mode}_mesh", {}).get("row")
        if mesh_row is not None:
            mesh_row.hide()
        record_ui_performance_step(UI_STEP_PAGE_LAYOUT_SYNCHRONIZED)

    def _sync_left_panel_stack_height(self) -> None:
        page = self.stacked_widget.currentWidget()
        if page is None:
            return
        content_height = self._mode_page_content_height(page)
        available_height = self._property_stack_available_height()
        target_height = self._target_stack_height(content_height, available_height)
        if self.stacked_widget.minimumHeight() == target_height:
            return
        self.stacked_widget.setFixedHeight(target_height)

    def _property_stack_available_height(self) -> int:
        layout = self.left_panel.layout()
        margins = layout.contentsMargins()
        return max(0, self.left_panel.height() - margins.top() - margins.bottom())

    def _target_stack_height(self, content_height: int, available_height: int) -> int:
        return available_height or content_height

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
        self.origin_reference_scene = None

        self.preview_loading_label = QLabel("Preparing 3D preview...", self.preview_container)
        self.preview_loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_loading_label.setStyleSheet(
            "background: #F7F7F7; border: 1px solid #B8B8B8; border-radius: 2px; "
            "padding: 10px; color: #4A5670; font-weight: 600;"
        )
        self.preview_layout.addWidget(self.preview_loading_label, 0, 0)
        self.preview_loading_label.hide()
        self.export_btn = QPushButton(self.preview_container)
        self.export_btn.setFixedSize(CAMERA_VIEW_PAIR_BUTTON_WIDTH, CAMERA_VIEW_BUTTON_HEIGHT)
        self.export_btn.setIcon(QIcon(str(image_asset_path("camera_export.svg"))))
        self.export_btn.setIconSize(QSize(CAMERA_VIEW_ACTION_ICON_SIZE, CAMERA_VIEW_ACTION_ICON_SIZE))
        self.export_btn.setToolTip(VIEWPORT_EXPORT_DIALOG_TITLE)
        self.export_btn.setAccessibleName(VIEWPORT_EXPORT_DIALOG_TITLE)
        set_button_family(self.export_btn, ButtonFamily.VIEW_TOOL)
        self.export_btn.setStyleSheet(self._header_button_style(C_BTN_BLUE, font_size=DISPLAY_CONTROL_FONT_SIZE, font_weight=400))
        self.export_btn.clicked.connect(self.open_export_dialog)

        self.preview_image_label = QLabel(self.preview_container)
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setStyleSheet(
            "background: #F7F7F7; border: 1px solid #B8B8B8; border-radius: 2px; padding: 6px;"
        )
        self.preview_image_label.setScaledContents(True)
        self.preview_image_label.hide()
        self.preview_layout.addWidget(self.preview_image_label, 0, 0)

        from ui_components.chunked_generation_controller import ChunkedGenerationController

        self.chunked_generation = ChunkedGenerationController(self)
        self.viewport_view_buttons = {}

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
        self.section_button = make_view_tool_button("Section", width=75)
        self.section_button.clicked.connect(self._on_section_button_toggled)
        self.surface_select_button = make_view_tool_button(SURFACE_SELECT_BUTTON_LABEL, width=75)
        self.surface_select_button.setToolTip(SURFACE_SELECT_BUTTON_TOOLTIP)
        self.surface_select_button.clicked.connect(self._on_surface_selection_button_toggled)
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
        rotate_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)
        rotate_row = QHBoxLayout(rotate_wrap)
        rotate_row.setContentsMargins(0, 0, 0, 0)
        rotate_row.setSpacing(CAMERA_VIEW_PAIR_SPACING)
        self.view_rotate_minus_btn = QPushButton("←")
        self.view_rotate_plus_btn = QPushButton("→")
        for btn, angle, tooltip in (
            (self.view_rotate_minus_btn, 90, "Rotate view left"),
            (self.view_rotate_plus_btn, -90, "Rotate view right"),
        ):
            btn.setFixedSize(24, CAMERA_VIEW_BUTTON_HEIGHT)
            btn.setToolTip(tooltip)
            btn.setStyleSheet(
                self._modern_view_button_style()
                + f"QPushButton {{ font-size: {DISPLAY_CONTROL_FONT_SIZE}; font-weight: 900; padding: 0px; }}"
            )
            btn.clicked.connect(lambda _checked=False, a=angle: self.rotate_camera_roll(a))
            rotate_row.addWidget(btn)
        view_group_layout.addWidget(rotate_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.view_buttons = {}
        camera_view_layout = QVBoxLayout()
        camera_view_layout.setContentsMargins(0, 0, 0, 0)
        camera_view_layout.setSpacing(3)
        camera_view_rows = []
        for _ in range(3):
            row_wrap = QWidget()
            row_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)
            row_layout = QHBoxLayout(row_wrap)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(CAMERA_VIEW_PAIR_SPACING)
            camera_view_rows.append(row_layout)
            camera_view_layout.addWidget(row_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        for index, name in enumerate(CAMERA_VIEW_BUTTON_NAMES):
            btn = CameraViewButton(self, name)
            btn.setCheckable(True)
            set_button_family(btn, ButtonFamily.VIEW_TOOL)
            icon_name = CAMERA_VIEW_BUTTON_ICONS.get(name)
            btn.setText("" if icon_name else CAMERA_VIEW_BUTTON_LABELS[name])
            if icon_name:
                btn.setIcon(QIcon(str(image_asset_path(icon_name))))
                btn.setIconSize(QSize(CAMERA_VIEW_ICON_SIZE, CAMERA_VIEW_ICON_SIZE))
            btn.setToolTip(name)
            btn.setAccessibleName(CAMERA_VIEW_BUTTON_LABELS[name])
            btn.setFixedSize(CAMERA_VIEW_PAIR_BUTTON_WIDTH, CAMERA_VIEW_BUTTON_HEIGHT)
            btn.setStyleSheet(self._modern_view_button_style())
            btn.clicked.connect(lambda _, v=name: self.set_camera_view(v))
            self.view_buttons[name] = btn
            if index < 6:
                camera_view_rows[index // 2].addWidget(btn)
            else:
                btn.setFixedWidth(24)
                rotate_row.addWidget(btn)
        view_group_layout.addLayout(camera_view_layout)
        self.render_button = make_view_tool_button(
            RENDER_VIEW_BUTTON_LABEL,
            width=CAMERA_VIEW_CONTROL_WIDTH,
        )
        self.render_button.setFixedHeight(CAMERA_VIEW_BUTTON_HEIGHT)
        self.render_button.setToolTip(RENDER_VIEW_BUTTON_TOOLTIP)
        self.render_button.clicked.connect(self.show_render_settings)
        render_row = QHBoxLayout()
        render_row.setContentsMargins(0, 0, 0, 0)
        render_row.setSpacing(1)
        self.render_button.setFixedWidth(72)
        self.export_btn.setFixedWidth(28)
        render_row.addWidget(self.render_button)
        render_row.addWidget(self.export_btn)
        view_group_layout.addLayout(render_row)

        self.axes_group = QGroupBox("Axes")
        self.axes_group.setStyleSheet(display_control_group_style())
        axes_layout = QVBoxLayout(self.axes_group)
        axes_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)
        axes_layout.setSpacing(3)
        self.axis_view_buttons = {}
        for name, opposite_name in [("X", "X'"), ("Y", "Y'"), ("Z", "Z'")]:
            row_wrap = QWidget()
            row_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)
            row_layout = QHBoxLayout(row_wrap)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(CAMERA_VIEW_PAIR_SPACING)
            for axis_name in (name, opposite_name):
                btn = QPushButton(axis_name)
                set_axis_view_purpose(btn, axis_name)
                btn.setCheckable(True)
                btn.setFixedSize(CAMERA_VIEW_PAIR_BUTTON_WIDTH, CAMERA_VIEW_BUTTON_HEIGHT)
                set_button_family(btn, ButtonFamily.AXIS)
                btn.setStyleSheet(axis_button_style(checked=False, radius=8, font_weight=400))
                btn.clicked.connect(lambda _, v=axis_name: self.set_camera_view(v))
                self.axis_view_buttons[axis_name] = btn
                row_layout.addWidget(btn)
            axes_layout.addWidget(row_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        fit_group_box_to_contents(self.axes_group)

        fit_group_box_to_contents(self.view_group)

        self.display_group = ClickableGroupBox(
            "Display >",
            lambda global_pos: self._show_display_scalar_settings_menu(global_pos),
        )
        self._apply_display_group_style()
        display_layout = QVBoxLayout(self.display_group)
        display_layout.setContentsMargins(5, 10, 5, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN)
        display_layout.setSpacing(3)
        for first, second in ((self.material_color_button, self.display_mesh_edges_button),
                              (self.gradient_button, self.csa_button),
                              (self.field_view_button, self.section_button)):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(CAMERA_VIEW_PAIR_SPACING)
            for button in (first, second):
                button.setFixedSize(CAMERA_VIEW_PAIR_BUTTON_WIDTH, CAMERA_VIEW_BUTTON_HEIGHT)
                button.setStyleSheet(button.styleSheet() + "QPushButton { font-size: 11px; padding: 0px; }")
                row.addWidget(button)
            display_layout.addLayout(row)
        fit_group_box_to_contents(self.display_group)
        viewer_row.addWidget(self.preview_container, stretch=1)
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
        cam_scroll.setStyleSheet(right_toolbar_background_style())
        cam_scroll.setWidget(cam_controls)
        cam_scroll.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        cam_scroll.setFixedWidth(cam_controls.sizeHint().width() + cam_scroll.verticalScrollBar().sizeHint().width())
        viewer_row.addWidget(cam_scroll)
        outer.addLayout(viewer_row, stretch=1)

        self.preview_hint = QLabel(self._empty_preview_text())
        self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_hint.setStyleSheet(
            "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
            "padding: 9px; border-radius: 2px; color: #4A5670;"
        )
        outer.addWidget(self.preview_hint)

        self.right_panel = panel
        QTimer.singleShot(0, self._initialize_preview_viewport)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._schedule_layout_refresh()

    def keyPressEvent(self, event) -> None:
        # Child editors and popup menus get the first chance to consume Escape.
        commands = getattr(self, "workspace_commands", None)
        if event.key() == Qt.Key.Key_Escape and commands is not None and commands.busy():
            commands.stop()
            event.accept()
            return
        super().keyPressEvent(event)

    def _schedule_layout_refresh(self) -> None:
        timer = getattr(self, "_layout_refresh_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(LAYOUT_REFRESH_DELAY_MS)
            timer.timeout.connect(self._apply_layout_refresh)
            self._layout_refresh_timer = timer
        timer.start()

    def _apply_layout_refresh(self) -> None:
        self.workbench_toolbar.fit_navigation()
        self.navigation_builder.fit_sub_tabs()
        if hasattr(self, "_sync_left_panel_stack_height"):
            self._sync_left_panel_stack_height()
        layout = getattr(getattr(self, "left_panel", None), "layout", lambda: None)()
        if layout is not None:
            layout.activate()
        central = self.centralWidget()
        if central is not None:
            central.update()

    def build_status_bar(self) -> None:
        frame = QFrame()
        frame.setObjectName("PanelFrame")
        self.status_frame = frame
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 5, 14, 5)
        self.status = ScrollingStatusLabel(self.tr("ready"))
        self.status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse |
            Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.status.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.status.setCursor(Qt.CursorShape.IBeamCursor)

        self.spinner = OperationProgressBar(self._sync_status_stop_button)
        self.spinner.setRange(0, 100)
        self.spinner.setValue(0)
        self.spinner.setFixedSize(
            GENERATION_PROGRESS_BAR_WIDTH,
            GENERATION_PROGRESS_BAR_HEIGHT,
        )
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
        self.status_stop_button = QPushButton(UI_LABELS["EN"]["stop_operation"])
        self.status_stop_button.setFixedSize(56, ACTION_BUTTON_HEIGHT)
        self.status_stop_button.setToolTip("Stop the active operation")
        self.status_stop_button.setStyleSheet(
            f"QPushButton {{ background: {C_BTN_RED}; color: #FFFFFF; border: 1px solid #702419; "
            "border-radius: 6px; padding: 0px 8px; font-size: 11px; font-weight: 800; }"
            "QPushButton:hover { background: #B74735; border: 1px solid #5C1D14; }"
            "QPushButton:pressed { background: #702419; }"
        )
        self.status_stop_button.clicked.connect(self.stop_active_operations)
        self.status_stop_button.hide()

        self._progress_timer = QTimer(self)
        self._progress_timer.timeout.connect(self._update_generation_progress)

        layout.addWidget(self.status, 1)
        layout.addWidget(self.spinner)
        layout.addWidget(self.status_message_button)
        layout.addWidget(self.sound_button)
        register_texture_action_buttons(self)
        layout.addWidget(self.status_stop_button)
        self.main_layout.addWidget(frame)
        self.status_notifications = StatusNotificationController(
            frame, self.status, self.status_message_button
        )
        from .workspace_command_state import WorkspaceCommandState
        self.workspace_commands = WorkspaceCommandState(self)

    def _sync_status_stop_button(self, visible: bool) -> None:
        button = getattr(self, "status_stop_button", None)
        if button is not None:
            button.hide()
        commands = getattr(self, "workspace_commands", None)
        if commands is not None:
            commands.sync()

    def _empty_preview_text(self, mode: str | None = None) -> str:
        mode = mode or getattr(self, "current_mode", "Model")
        label = getattr(self, "mode_titles", {}).get(mode, mode)
        return preview_empty_state_text(str(label), getattr(self, "current_language", "EN"))

    def _show_status_message(self) -> None:
        message = self.status_notifications.history_text() or self.status.text()
        product_information = format_status_product_information(
            getattr(self, "current_model", None),
            getattr(self, "current_mesh", None),
            bool(getattr(self, "current_model_is_visual_preview", False)),
        )
        self.status_notifications.mark_read()
        show_status_message(self, message, product_information)

    def publish_status_notification(
        self,
        message: str,
        severity: StatusSeverity = StatusSeverity.INFORMATION,
    ) -> None:
        """Publish a retained status notification with semantic styling."""
        self.status_notifications.publish(message, severity)

    def _update_generation_progress(self) -> None:
        progress = self._active_generation_progress()
        if not progress.stage or progress.percent >= 100:
            return
        self.spinner.setValue(progress.percent)
        self.spinner.setFormat(self._generation_progress_text(progress))
        self.status.setText(generation_stage_display_text(progress.stage) + "...")

    @staticmethod
    def _generation_progress_text(progress: GenerationProgress) -> str:
        return GENERATION_PROGRESS_FORMAT.format(
            percent=progress.percent,
            stage=generation_stage_display_text(progress.stage),
        )

    def _active_generation_progress(self) -> GenerationProgress:
        """Read real progress from the active injected generation worker."""
        worker = getattr(getattr(self, "generation_lifecycle", None), "active_worker", None)
        generator = getattr(worker, "model_generator", None)
        if generator is None:
            return GenerationProgress("", 0)
        if hasattr(generator, "current_progress"):
            return generator.current_progress()
        stage = generator.current_stage()
        return GenerationProgress(stage, generation_stage_percent(stage))
