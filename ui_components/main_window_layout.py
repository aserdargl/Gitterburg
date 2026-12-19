
import logging
from PySide6.QtWidgets import QGroupBox, QScrollArea
from .compact_inspector import CompactInspector
from .conical_support_controls import ConicalSupportControls
from .view_cube import ViewCube
from .camera_view_orientation import camera_vectors
from .fdm_plate_view import BuildPlateView
from .weave_view import WeaveView
from .right_toolbar_controls import (
    CameraViewButton, ClickableGroupBox, RightToolbarScrollArea, RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME,
    RIGHT_TOOLBAR_DISPLAY_BOTTOM_MARGIN, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN, RIGHT_TOOLBAR_GROUP_TOP_MARGIN,
    RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_SCROLL_OBJECT_NAME,
    configure_camera_button, configure_toolbar_button,
    right_toolbar_background_style,
)
import traceback
from importlib import metadata
from math import cos, radians, sin

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QSplitter, QStackedLayout, QStyle, QVBoxLayout, QWidget,
)

from constants import (
    ACTION_BUTTON_HEIGHT,
    C_BTN_BLUE,
    C_BTN_RED,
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
from .button_styles import (
    ButtonFamily,
    display_control_group_style,
    display_toggle_button_style,
    header_button_style,
    set_button_family,
    view_tool_button_style,
    viewport_toolbar_button_style,
)
from .button_factory import make_display_toggle_button, make_header_icon_button, make_view_tool_button
from .icon_button_constants import IconName, header_icon_purpose
from .native_workbench import create_mode_stack, install_mode_page
from .scrolling_status_label import ScrollingStatusLabel
from .render_camera_constants import (
    CAMERA_AXIS_DIRECTIONS,
    CAMERA_VIEW_AXIS_NAMES,
    CAMERA_VIEW_BUTTON_ICONS,
    CAMERA_VIEW_BUTTON_LABELS,
    CAMERA_VIEW_BUTTON_NAMES,
    CAMERA_VIEW_CONTROL_WIDTH,
    CAMERA_VIEW_PAIR_SPACING,
    CAMERA_VIEW_PAIR_BUTTON_WIDTH,
    CAMERA_VIEW_ROW_SPACING,
    CURSOR_ZOOM_MIN_PARALLEL_SCALE,
    CURSOR_ZOOM_STEP_FACTOR,
    CURSOR_ZOOM_WHEEL_DELTA,
    RENDER_VIEW_BUTTON_TOOLTIP,
)
from .scalar_bar_interaction_filter import ScalarBarInteractionFilter
from .texture_actions_dock import register_texture_action_buttons
from .status_message_dialog import StatusMessageDialog
from .status_message_dialog_constants import STATUS_MESSAGE_BUTTON_TOOLTIP
from .status_notification_controller import StatusNotificationController
from .status_notification_model import StatusSeverity
from .status_product_information import format_status_product_information
from .viewport_cursor_zoom import ViewportCursorZoomController
from .command_bar_constants import INSPECTOR_DEFAULT_WIDTH
from .workbench_styles import workbench_stylesheet
from .feature_workbench import FeatureWorkbench
from .operation_progress_bar import OperationProgressBar
from .origin_reference_scene import OriginReferenceScene, style_viewport_axes
from .preview_empty_state import preview_empty_state_text


logger = logging.getLogger(__name__)


class MainWindowLayoutMixin:
    def _initialize_preview_viewport(self) -> None:
        if getattr(self, "preview_vtk_widget", None) is not None:
            return

        try:
            self.preview_loading_label.show()
            import vedo
            import vtk
            from .corner_axes_interaction import CORNER_AXES_VIEWPORT, CornerAxesInteraction
            from .cursor_zoom_vtk_interactor import CursorZoomVTKInteractor

            self._ensure_vedo_version_string(vedo)
            zoom_controller = ViewportCursorZoomController(
                CURSOR_ZOOM_STEP_FACTOR,
                CURSOR_ZOOM_WHEEL_DELTA,
                CURSOR_ZOOM_MIN_PARALLEL_SCALE,
            )
            self.preview_vtk_widget = CursorZoomVTKInteractor(self.preview_container, zoom_controller)
            supports = getattr(self, "conical_supports", None)
            if supports is not None:
                self.preview_vtk_widget.installEventFilter(supports)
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
            self.corner_axes_actor.SetShaftTypeToLine()
            self.corner_axes_actor.SetConeRadius(0.22)
            self.corner_axes_actor.SetNormalizedLabelPosition(1.06, 1.06, 1.06)
            style_viewport_axes(self.corner_axes_actor, font_size=12)
            for shaft in (
                self.corner_axes_actor.GetXAxisShaftProperty(),
                self.corner_axes_actor.GetYAxisShaftProperty(),
                self.corner_axes_actor.GetZAxisShaftProperty(),
            ):
                shaft.SetLineWidth(2.0)
            self.orientation_widget = vtk.vtkOrientationMarkerWidget()
            self.orientation_widget.SetOrientationMarker(self.corner_axes_actor)
            self.orientation_widget.SetInteractor(self.preview_interactor)
            self.orientation_widget.SetViewport(*CORNER_AXES_VIEWPORT)
            self.orientation_widget.SetEnabled(1)
            self.orientation_widget.InteractiveOff()
            self.preview_vtk_widget.bind_corner_axes(
                CornerAxesInteraction(self.orientation_widget, self.corner_axes_actor,
                                      lambda axis: self.set_camera_view(axis, world_axes=True)),
            )

            render_window = self.preview_vtk_widget.GetRenderWindow()
            self.origin_reference_scene = OriginReferenceScene(vtk, self.plotter.renderer, render_window)
            self.plotter.renderer.GetActiveCamera().SetParallelProjection(not self._viewport_perspective)
            self.origin_reference_scene.show()
            self.surface_interaction_controller = self.selection_controller_factory.create_surface(
                self.plotter,
                self.preview_interactor,
                self.origin_reference_scene.renderer,
                self._on_viewport_surface_changed,
            )
            self.preview_vtk_widget.bind_surface_controller(self.surface_interaction_controller)
            self.plotter.render()
            self.perspective_button.setEnabled(self.right_preview_stack.currentWidget() is self.geometry_preview_panel)
            self.view_cube.bind_camera(
                self.plotter.renderer.GetActiveCamera(),
                active=lambda: self.right_preview_stack.currentWidget() is self.geometry_preview_panel,
            )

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
        else:
            self._sync_three_viewport()

    def _sync_three_viewport(self):
        printing = getattr(self, "current_main_tab", None) in {"fdm", "sla"}
        enabled = printing and self.right_preview_stack.currentWidget() is self.geometry_preview_panel
        if self._three_viewport is None and enabled and self.preview_vtk_widget is not None:
            from .plate_webgl_scheme import plate_scheme_registered

            if plate_scheme_registered():
                try:
                    from .three_viewport import ThreeViewport

                    self._three_viewport = ThreeViewport(self.preview_vtk_widget)
                except (ImportError, OSError, RuntimeError):
                    logger.exception("Could not initialize the Three.js viewport")
            if self._three_viewport is None:
                self.preview_loading_label.setText("Three.js preview unavailable.")
                self.preview_loading_label.show()
                self.preview_loading_label.raise_()
        elif not enabled and self.preview_vtk_widget is not None and self._three_viewport is None:
            self.preview_loading_label.hide()
        if self._three_viewport is not None:
            self._three_viewport.set_enabled(enabled)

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
    def _modern_view_button_style(accent: bool = False) -> str:
        return view_tool_button_style(accent)

    @staticmethod
    def _sub_tabs_display_button_style(active: bool = False) -> str:
        return display_toggle_button_style(active)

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
        self.stacked_widget = create_mode_stack(panel, len(self.all_modes))
        self.page_index_by_mode = {mode: index for index, mode in enumerate(self.all_modes)}
        self._created_mode_pages = set()
        self._grouped_inspectors = {}
        from .truss_feature_tree import TrussFeatureTree
        from modules.tpms.catalog import MAIN_TAB as tpms_tab
        self.truss_features = TrussFeatureTree(self, panel)
        self.tpms_features = TrussFeatureTree(self, panel, tpms_tab)
        from modules.porous.catalog import MAIN_TAB as porous_tab
        self.porous_features = TrussFeatureTree(self, panel, porous_tab)
        self.family_defaults = {}
        self.family_trees = {"lattice": self.truss_features, "tpms": self.tpms_features,
                             "porous": self.porous_features}
        for tree in self.family_trees.values():
            tree.ribbon.install_menu(tree)
            self.main_layout.addWidget(tree.ribbon)
            layout.addWidget(tree)
        layout.addWidget(self.stacked_widget, 1)
        self.left_panel_default_width = INPUT_PANEL_DEFAULT_WIDTH
        self.left_panel = panel
        self.conical_supports = ConicalSupportControls(self)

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

    def _build_mode_page_incrementally(self, mode, on_done, on_failed, prepared=None) -> None:
        from ui_components.gui_slices import GuiSlices

        # Batch cheap construction steps so timer wakeups don't dominate first open.
        # Leave time for paints and input between batches.
        GuiSlices(self, self._ensure_mode_page_steps(mode, prepared), on_done, on_failed,
                  budget_seconds=.008, interval_ms=1)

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
        self._bind_mode_page_state(mode, set(self.inputs) - previous_keys)
        yield
        inspector = None
        if isinstance(page, QScrollArea):
            inspector = getattr(page, "_prepared_inspector", None)
            if inspector is None:
                inspector = CompactInspector(
                    page, self.page_meta.get(mode, {}), self.current_language, mode, incremental=True,
                )
                yield from inspector.group_steps()
            yield from inspector.size_control_steps()
        self._finalize_mode_page_layout(mode, activate=False)
        yield
        index = self.page_index_by_mode[mode]
        self._install_mode_page(mode, index, page, select=False, inspector=inspector)

    def _create_timed_mode_page(self, mode: str) -> tuple[QWidget, set[str]]:
        """Create one lazy mode page and report its construction time."""
        previous_input_keys = set(self.inputs)
        page = self.page_builder.create_mode_page(mode)
        record_ui_performance_step(UI_STEP_MODE_PAGE_CREATED)
        return page, set(self.inputs) - previous_input_keys

    def _install_mode_page(self, mode: str, index: int, page: QWidget, *, select=True,
                           inspector: CompactInspector | None = None) -> None:
        """Replace a lazy placeholder with its completed mode page."""
        if isinstance(page, QScrollArea):
            self._grouped_inspectors[mode] = inspector or CompactInspector(
                page, self.page_meta.get(mode, {}), self.current_language, mode,
            )
        # Removing the active placeholder first would show another page and
        # lay out its entire tree before immediately hiding it again.
        install_mode_page(self.stacked_widget, index, page, select)
        self._created_mode_pages.add(mode)
        supports = getattr(self, "conical_supports", None)
        if supports is not None:
            supports.attach_to_current_page()
        record_ui_performance_step(UI_STEP_MODE_PAGE_INSTALLED)

    def _bind_mode_page_state(self, mode: str, new_input_keys: set[str]) -> None:
        """Restore persisted values and attach future state-save bindings."""
        if hasattr(self, "family_trees") and mode in self.truss_features.modes and mode in self.tpms_features.modes:
            from .family_feature_state import capture_page
            self.family_defaults[mode] = capture_page(self, mode, new_input_keys)
        if hasattr(self, "_apply_pending_left_panel_state_for_mode"):
            self._apply_pending_left_panel_state_for_mode(mode, new_input_keys)
        record_ui_performance_step(UI_STEP_RESTORED_STATE_APPLIED)
        if hasattr(self, "_bind_left_panel_state_save_for_mode"):
            self._bind_left_panel_state_save_for_mode(mode, new_input_keys)
        record_ui_performance_step(UI_STEP_STATE_BINDINGS_CREATED)

    def _finalize_mode_page_layout(self, mode: str, *, activate=True) -> None:
        """Synchronize the left-panel geometry for a newly created page."""
        mesh_row = self.input_meta.get(f"{mode}_mesh", {}).get("row")
        if mesh_row is not None:
            mesh_row.hide()
        if activate:
            self._sync_left_panel_stack_height()
        record_ui_performance_step(UI_STEP_PAGE_LAYOUT_SYNCHRONIZED)

    def _sync_left_panel_stack_height(self) -> None:
        self.left_panel.layout().invalidate()
        self.left_panel.layout().activate()

    def _property_stack_available_height(self) -> int:
        layout = self.left_panel.layout()
        margins = layout.contentsMargins()
        occupied = 0
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is not None and widget is not self.stacked_widget and not widget.isHidden():
                occupied += widget.sizeHint().height() + layout.spacing()
        return max(0, self.left_panel.contentsRect().height() - margins.top() - margins.bottom() - occupied)

    def _target_stack_height(self, content_height: int, available_height: int) -> int:
        return available_height or content_height

    def build_right_panel(self) -> None:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setMinimumWidth(480)
        outer = QHBoxLayout(panel)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(5)
        self.right_preview_stack = QStackedLayout()
        outer.addLayout(self.right_preview_stack, stretch=1)
        self.right_preview_stack.setContentsMargins(0, 0, 0, 0)
        self.geometry_preview_panel = QWidget(panel)
        self.right_preview_stack.addWidget(self.geometry_preview_panel)
        preview_column = QVBoxLayout(self.geometry_preview_panel)
        preview_column.setSpacing(5)
        preview_column.setContentsMargins(0, 0, 0, 0)

        self.preview_container = QWidget(self.geometry_preview_panel)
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
        configure_camera_button(
            self.export_btn, "camera_export.svg", VIEWPORT_EXPORT_DIALOG_TITLE, CAMERA_VIEW_PAIR_BUTTON_WIDTH,
            primary=True,
        )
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
        self._three_viewport = None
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
        set_button_family(self.material_color_button, ButtonFamily.DISPLAY_TOGGLE)
        self.material_color_button.setToolTip(MATERIAL_COLOR_DISPLAY_BUTTON_TOOLTIP)
        self.material_color_button.clicked.connect(self.open_appearance_dialog)
        self.display_mesh_edges_button = self._make_display_mesh_edges_button()
        self.section_button = make_view_tool_button("Section", width=75)
        self.section_button.clicked.connect(self._on_section_button_toggled)
        self.surface_select_button = make_view_tool_button(SURFACE_SELECT_BUTTON_LABEL, width=75)
        self.surface_select_button.setToolTip(SURFACE_SELECT_BUTTON_TOOLTIP)
        self.surface_select_button.clicked.connect(self._on_surface_selection_button_toggled)
        cam_col = QVBoxLayout()
        cam_col.setSpacing(1)
        cam_col.setContentsMargins(0, 0, 0, 0)
        self.view_group = QGroupBox("View")
        self.view_group.setStyleSheet(display_control_group_style())
        view_group_layout = QVBoxLayout(self.view_group)
        view_group_layout.setContentsMargins(
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_GROUP_TOP_MARGIN,
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN,
        )
        view_group_layout.setSpacing(CAMERA_VIEW_ROW_SPACING)
        view_group_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        rotate_wrap = QWidget()
        rotate_wrap.setFixedWidth(CAMERA_VIEW_CONTROL_WIDTH)
        rotate_row = QHBoxLayout(rotate_wrap)
        rotate_row.setContentsMargins(0, 0, 0, 0)
        rotate_row.setSpacing(CAMERA_VIEW_PAIR_SPACING)
        self.view_rotate_minus_btn = QPushButton()
        self.view_rotate_plus_btn = QPushButton()
        for btn, angle, icon, tooltip in (
            (self.view_rotate_minus_btn, 90, "camera_roll_left.svg", "Rotate view left"),
            (self.view_rotate_plus_btn, -90, "camera_roll_right.svg", "Rotate view right"),
        ):
            configure_camera_button(btn, icon, tooltip, CAMERA_VIEW_PAIR_BUTTON_WIDTH)
            btn.clicked.connect(lambda _checked=False, a=angle: self._roll_viewport_view(a))
            rotate_row.addWidget(btn)
        view_group_layout.addWidget(rotate_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.view_buttons = {}
        camera_view_layout = QVBoxLayout()
        camera_view_layout.setContentsMargins(0, 0, 0, 0)
        camera_view_layout.setSpacing(CAMERA_VIEW_ROW_SPACING)
        camera_view_rows = []
        for _ in range(len(CAMERA_VIEW_BUTTON_NAMES) // 2):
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
            configure_camera_button(
                btn, CAMERA_VIEW_BUTTON_ICONS[name], CAMERA_VIEW_BUTTON_LABELS[name], CAMERA_VIEW_PAIR_BUTTON_WIDTH,
            )
            btn.clicked.connect(lambda _, v=name: self._set_viewport_view(v))
            self.view_buttons[name] = btn
            camera_view_rows[index // 2].addWidget(btn)
        view_group_layout.addLayout(camera_view_layout)
        self.perspective_button = make_view_tool_button("Perspective", width=CAMERA_VIEW_CONTROL_WIDTH)
        self.perspective_button.setEnabled(False)
        self.perspective_button.toggled.connect(self.set_viewport_perspective)
        self.perspective_button.toggled.connect(self._schedule_left_panel_state_save)
        view_group_layout.addWidget(self.perspective_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.render_group = QGroupBox("Render")
        self.render_group.setStyleSheet(display_control_group_style())
        render_row = QHBoxLayout(self.render_group)
        render_row.setContentsMargins(
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_GROUP_TOP_MARGIN,
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN,
        )
        render_row.setSpacing(CAMERA_VIEW_PAIR_SPACING)
        render_row.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.render_button = QPushButton()
        self.render_button.setCheckable(True)
        configure_camera_button(
            self.render_button, "camera_render.svg", RENDER_VIEW_BUTTON_TOOLTIP, CAMERA_VIEW_PAIR_BUTTON_WIDTH,
        )
        self.render_button.clicked.connect(self.show_render_settings)
        render_row.addWidget(self.render_button)
        render_row.addWidget(self.export_btn)

        self.view_cube = ViewCube()
        self.view_cube.orientation_selected.connect(self._set_viewport_cube_orientation)
        self.view_cube.orbit_requested.connect(self._orbit_viewport_cube)

        self.display_group = ClickableGroupBox(
            "Display >",
            lambda global_pos: self._show_display_scalar_settings_menu(global_pos),
        )
        self._apply_display_group_style()
        display_layout = QVBoxLayout(self.display_group)
        display_layout.setContentsMargins(
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_GROUP_TOP_MARGIN,
            RIGHT_TOOLBAR_GROUP_SIDE_MARGIN, RIGHT_TOOLBAR_DISPLAY_BOTTOM_MARGIN,
        )
        display_layout.setSpacing(CAMERA_VIEW_ROW_SPACING)
        display_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        for button in (
            self.material_color_button, self.display_mesh_edges_button, self.gradient_button,
            self.csa_button, self.field_view_button, self.section_button,
        ):
            configure_toolbar_button(button, CAMERA_VIEW_CONTROL_WIDTH)
            if button is not self.material_color_button:
                checked_color = C_BTN_BLUE if button is self.display_mesh_edges_button else None
                button.setStyleSheet(viewport_toolbar_button_style(checked_color=checked_color))
            display_layout.addWidget(button)
        self._sync_material_color_controls()
        preview_column.addWidget(self.preview_container, stretch=1)
        cam_col.addWidget(self.view_cube, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        cam_col.addWidget(self.view_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.display_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.render_group, alignment=Qt.AlignmentFlag.AlignTop)
        for group in (self.view_group, self.render_group, self.display_group):
            group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        cam_col.addStretch(1)
        cam_controls = QWidget()
        cam_controls.setObjectName(RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME)
        cam_controls.setLayout(cam_col)
        cam_controls.setMinimumWidth(cam_controls.sizeHint().width())
        cam_scroll = RightToolbarScrollArea((view_group_layout, display_layout, render_row))
        cam_scroll.setObjectName(RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)
        cam_scroll.setFrameShape(QFrame.Shape.NoFrame)
        cam_scroll.setWidgetResizable(True)
        cam_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cam_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        cam_scroll.setStyleSheet(right_toolbar_background_style())
        cam_scroll.setWidget(cam_controls)
        cam_scroll.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        cam_scroll.setFixedWidth(cam_controls.sizeHint().width() + cam_scroll.verticalScrollBar().sizeHint().width())
        view_column = QFrame(panel)
        view_column.setObjectName("PanelFrame")
        view_column_layout = QVBoxLayout(view_column)
        view_column_layout.setContentsMargins(2, 2, 2, 2)
        view_column_layout.setSpacing(2)
        view_column_layout.addWidget(cam_scroll, stretch=1)
        outer.addWidget(view_column)

        active_plate = None

        def sync_view_controls(index):
            nonlocal active_plate
            widget = self.right_preview_stack.widget(index)
            geometry_active = widget is self.geometry_preview_panel
            plate_active = isinstance(widget, (BuildPlateView, WeaveView))
            self.view_cube.setEnabled(geometry_active or plate_active)
            self.view_group.setEnabled(geometry_active or plate_active)
            self.perspective_button.setEnabled(geometry_active and self.plotter is not None)
            self.display_group.setEnabled(geometry_active)
            self.render_group.setEnabled(geometry_active)
            if active_plate is not None:
                active_plate.orientation_changed.disconnect(self._update_plate_cube)
            active_plate = widget if plate_active else None
            if active_plate is not None:
                active_plate.orientation_changed.connect(self._update_plate_cube)
                self._update_plate_cube(*active_plate.view_orientation())
            elif geometry_active and self.plotter is not None:
                self.view_cube.sync_camera(self.plotter.renderer.GetActiveCamera())

        self.right_preview_stack.currentChanged.connect(sync_view_controls)
        self.right_preview_stack.currentChanged.connect(self._sync_three_viewport)

        self.preview_hint = QLabel(self._empty_preview_text())
        self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_hint.setStyleSheet(
            "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
            "padding: 9px; border-radius: 2px; color: #4A5670;"
        )
        preview_column.addWidget(self.preview_hint)

        self.right_panel = panel
        QTimer.singleShot(0, self._initialize_preview_viewport)

    def _update_plate_cube(self, direction, up):
        self.view_cube.set_camera_vectors(direction, up)
        self._sync_view_button_states("")

    def _set_viewport_view(self, name):
        widget = self.right_preview_stack.currentWidget()
        if not isinstance(widget, (BuildPlateView, WeaveView)):
            self.set_camera_view(name)
            return
        axis = CAMERA_VIEW_AXIS_NAMES.get(name, name)
        direction = next((vector for vector, label in CAMERA_AXIS_DIRECTIONS.items() if label == axis), None)
        if direction is None:
            direction, up = camera_vectors(name)
        else:
            up = (0, 1, 0) if direction[2] else (0, 0, 1)
        self._sync_view_button_states(name if widget.request_camera(direction, up) else "")

    def _set_viewport_cube_orientation(self, direction):
        widget = self.right_preview_stack.currentWidget()
        if not isinstance(widget, (BuildPlateView, WeaveView)):
            self._select_view_cube_orientation(direction)
            return
        axis = CAMERA_AXIS_DIRECTIONS.get(direction)
        if axis is not None:
            self._set_viewport_view(next(name for name, label in CAMERA_VIEW_AXIS_NAMES.items() if label == axis))
        else:
            widget.request_camera(direction, (0, 0, 1))

    def _roll_viewport_view(self, angle):
        widget = self.right_preview_stack.currentWidget()
        if not isinstance(widget, (BuildPlateView, WeaveView)):
            self.rotate_camera_roll(angle)
            return
        angle = radians(angle)
        camera = widget.orbit if isinstance(widget, BuildPlateView) else widget
        right, up, direction = camera.camera_axes()
        widget.request_camera(direction, up * cos(angle) + right * sin(angle))

    def _orbit_viewport_cube(self, direction, up):
        widget = self.right_preview_stack.currentWidget()
        if isinstance(widget, (BuildPlateView, WeaveView)):
            widget.set_camera(direction, up)
        else:
            self._orbit_from_view_cube(direction, up)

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
        self.status = ScrollingStatusLabel()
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
        self._status_message_dialog = None
        self.status_message_button = QPushButton("")
        self.status_message_button.setCheckable(True)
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
        frame.ensurePolished()
        frame.setFixedHeight(frame.sizeHint().height())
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
        if self._status_message_dialog is not None:
            self._status_message_dialog.close()
            return
        message = self.status_notifications.history_text() or self.status.text()
        product_information = format_status_product_information(
            getattr(self, "current_model", None),
            getattr(self, "current_mesh", None),
            bool(getattr(self, "current_model_is_visual_preview", False)),
        )
        self.status_notifications.mark_read()
        dialog = StatusMessageDialog(message, self, product_information)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.finished.connect(self._clear_status_message_dialog)
        self._status_message_dialog = dialog
        self.status_message_button.setChecked(True)
        dialog.show()

    def _clear_status_message_dialog(self) -> None:
        self._status_message_dialog = None
        self.status_message_button.setChecked(False)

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
