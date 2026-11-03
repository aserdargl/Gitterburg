from ui_components.text_selection import install_text_selection
import sys

from PySide6.QtCore import QLocale, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from branding import BrandProfile, active_brand
from services.window_size_state import bind_window_size_state
from services.application_edition_policy import (
    available_main_tabs,
    available_sub_tabs,
    resolve_main_tab,
)
from core.acceleration_settings import set_rust_acceleration_enabled
from application_composition import build_default_main_window_dependencies

from constants import (
    WINDOW_GEOMETRY_KEY_MAIN_WINDOW,
)
from localization import (
    TEXTS,
)
from mode_catalog import MAIN_TABS, MODE_TITLES, PLACEHOLDER_MODES, SUB_TABS
from resources import brand_asset_path
from styles import get_global_stylesheet
from version_display import app_version_title
from ui_components import (
    _ComboScrollFilter,
    ModePageBuilder,
    NavigationBuilder,
    AppearanceMixin,
    MainWindowLayoutMixin,
    RenderMixin,
    UiEditMixin,
    UpdateMixin,
)
from ui_components.app_bootstrap_components import (
    ReadableToolTipFilter,
)
from ui_components.main_window_dependencies import MainWindowDependencies
from ui_components.feature_workbench import FeatureWorkbench
from ui_components.workbench_toolbar import WorkbenchToolbar
from ui_components.main_window_startup_constants import (
    INPUT_BUTTON_FONT_SIZE_PROPERTY,
    INPUT_TEXT_FONT_SIZE_PROPERTY,
    LIVE_PREVIEW_INTERVAL_MS,
    MAIN_WINDOW_DEFAULT_HEIGHT,
    MAIN_WINDOW_DEFAULT_WIDTH,
    MAIN_WINDOW_LAYOUT_MARGIN,
    MAIN_WINDOW_LAYOUT_SPACING,
    MAIN_WINDOW_MIN_HEIGHT,
    MAIN_WINDOW_MIN_WIDTH,
    SLIDER_PREVIEW_INTERVAL_MS,
    UPDATE_CHECK_DELAY_MS,
)
from ui_components.main_window_state import MainWindowInitialState, apply_main_window_initial_state

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
APP_VERSION = "1.1"
APP_UPDATE_SEQUENCE = 0
try:
    from app_version import APP_UPDATE_SEQUENCE, APP_VERSION
except ImportError:
    pass


from ui_components.main_window_form_mixin import MainWindowFormMixin
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.main_window_language_audio_mixin import MainWindowLanguageAudioMixin
from ui_components.background_task_mixin import BackgroundTaskMixin
from ui_components.workspace_objects_mixin import WorkspaceObjectsMixin

class GitterburgApp(
    WorkspaceObjectsMixin,
    MainWindowFormMixin,
    MainWindowModeStateMixin,
    MainWindowGenerationMixin,
    MainWindowGeometryProjectMixin,
    MainWindowLanguageAudioMixin,
    BackgroundTaskMixin,
    UiEditMixin,
    AppearanceMixin,
    MainWindowLayoutMixin,
    RenderMixin,
    UpdateMixin,
    QMainWindow,
):
    def __init__(
        self,
        dependencies: MainWindowDependencies,
        initial_state: MainWindowInitialState,
        brand_profile: BrandProfile | None = None,
    ):
        super().__init__()
        self.brand = brand_profile or active_brand()
        self._bind_dependencies(dependencies)
        self._initialize_application(initial_state)

    def _initialize_application(self, initial_state: MainWindowInitialState) -> None:
        install_text_selection(QApplication.instance())
        self._initialize_main_window_state(initial_state)
        self._initialize_theme_state()
        self._initialize_builders()
        self._initialize_mode_catalog(initial_state)
        self._configure_preview_timers()
        self._configure_window_shell()
        self._build_main_layout()
        self._build_main_content()
        self._install_application_filters()
        self._finish_startup()

    def _bind_dependencies(
        self,
        dependencies: MainWindowDependencies,
    ) -> None:
        self._bind_generation_dependencies(dependencies.generation)
        self._bind_region_dependencies(dependencies.region)
        self._bind_workspace_state_dependencies(dependencies.state)

    def _bind_generation_dependencies(self, dependencies) -> None:
        self.worker_factory = dependencies.worker_factory
        self.model_cache = dependencies.model_cache
        self.product_action_queue = dependencies.product_action_queue
        self.generation_lifecycle = dependencies.generation_lifecycle
        self.generation_dispatcher = dependencies.generation_dispatcher
        self.generation_status_formatter = dependencies.generation_status_formatter
        self.generation_request_builder = dependencies.generation_request_builder
        self.live_preview_policy = dependencies.live_preview_policy
        self.live_preview_signal_binder = dependencies.live_preview_signal_binder
        self.inline_live_slider_controller = dependencies.inline_live_slider_controller
        self.live_input_validation_controller = dependencies.live_input_validation_controller
        self.scalar_overlay_policy = dependencies.scalar_overlay_policy
        self.feature_render_memory = dependencies.feature_render_memory

    def _bind_region_dependencies(self, dependencies) -> None:
        self.region_generation_cleanup = dependencies.region_generation_cleanup
        self.region_live_preview_scheduler = dependencies.region_live_preview_scheduler
        self.region_model_cache_loader = dependencies.region_model_cache_loader
        self.region_single_model_builder = dependencies.region_single_model_builder
        self.region_studio_status_formatter = dependencies.region_studio_status_formatter
        self.selection_controller_factory = dependencies.selection_controller_factory

    def _bind_workspace_state_dependencies(self, dependencies) -> None:
        self.left_panel_state_repository = dependencies.left_panel_state_repository
        self.render_preset_repository = dependencies.render_preset_repository
        self.texture_history = dependencies.texture_history
        self.texture_operation_tree = dependencies.texture_operation_tree
        self.workspace_objects = dependencies.workspace_objects

    def _initialize_main_window_state(self, initial_state: MainWindowInitialState) -> None:
        apply_main_window_initial_state(self, initial_state, APP_VERSION)
        self._app_update_sequence = APP_UPDATE_SEQUENCE
        set_rust_acceleration_enabled(True)
        self._init_update_state()
        self._init_background_task_state()
        self._init_ui_edit_mode()

    def _initialize_theme_state(self) -> None:
        self.ui_theme = self._default_ui_theme()
        app = QApplication.instance()
        if app is not None:
            app.setProperty(INPUT_BUTTON_FONT_SIZE_PROPERTY, int(self.input_button_font_size))
            app.setProperty(INPUT_TEXT_FONT_SIZE_PROPERTY, int(self.input_text_font_size))
        self.theme_dialog = None

    def _initialize_builders(self) -> None:
        self.page_builder = ModePageBuilder(self)
        self.navigation_builder = NavigationBuilder(self)
        self.workbench_toolbar = WorkbenchToolbar(self)
        self.feature_workbench: FeatureWorkbench | None = None

    def _initialize_mode_catalog(self, initial_state: MainWindowInitialState) -> None:
        from services.tpms_morphology import DEFAULT_TPMS_MORPHOLOGY, DEFAULT_TPMS_SOLID_PHASE

        self.main_tabs = available_main_tabs(MAIN_TABS)
        self.sub_tabs_by_main = available_sub_tabs(SUB_TABS)
        self.placeholder_modes = PLACEHOLDER_MODES
        self.mode_titles = MODE_TITLES
        self.all_modes = [mode for main_tab_id, _label in self.main_tabs for mode in self.sub_tabs_by_main.get(main_tab_id, [])]
        self.current_main_tab = resolve_main_tab(initial_state.current_main_tab, self.sub_tabs_by_main)
        self.current_mode = self.sub_tabs_by_main[self.current_main_tab][0]
        self.tpms_morphology = DEFAULT_TPMS_MORPHOLOGY
        self.tpms_solid_phase = DEFAULT_TPMS_SOLID_PHASE
        self.tpms_morphology_selectors = {}

    def _install_application_filters(self) -> None:
        app = QApplication.instance()
        if app is not None:
            self._combo_scroll_filter = _ComboScrollFilter()
            app.installEventFilter(self._combo_scroll_filter)
        self._readable_tooltip_filter = ReadableToolTipFilter(self)
        if app is not None:
            app.installEventFilter(self._readable_tooltip_filter)

    def _configure_preview_timers(self) -> None:
        self.live_preview_timer = QTimer(self)
        self.live_preview_timer.setSingleShot(True)
        self.live_preview_timer.setInterval(LIVE_PREVIEW_INTERVAL_MS)
        self.live_preview_timer.timeout.connect(self._run_live_preview)

        self.slider_preview_mode = None
        self.slider_preview_timer = QTimer(self)
        self.slider_preview_timer.setSingleShot(True)
        self.slider_preview_timer.setInterval(SLIDER_PREVIEW_INTERVAL_MS)
        self.slider_preview_timer.timeout.connect(self._run_slider_preview)


    def _configure_window_shell(self) -> None:
        self.setWindowTitle(app_version_title())
        icon_path = brand_asset_path(self.brand.icon_relative_path)
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(MAIN_WINDOW_DEFAULT_WIDTH, MAIN_WINDOW_DEFAULT_HEIGHT)
        self.setMinimumSize(MAIN_WINDOW_MIN_WIDTH, MAIN_WINDOW_MIN_HEIGHT)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_MAIN_WINDOW)
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.setStyleSheet(get_global_stylesheet(self.ui_theme))
        self._apply_tooltip_style()

    def _build_main_layout(self) -> None:
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        self.main_layout = QVBoxLayout(main_widget)
        self.main_layout.setContentsMargins(
            MAIN_WINDOW_LAYOUT_MARGIN,
            MAIN_WINDOW_LAYOUT_MARGIN,
            MAIN_WINDOW_LAYOUT_MARGIN,
            MAIN_WINDOW_LAYOUT_MARGIN,
        )
        self.main_layout.setSpacing(MAIN_WINDOW_LAYOUT_SPACING)

    def _build_main_content(self) -> None:
        self.build_header()
        self.build_content()
        self.build_status_bar()

    def _finish_startup(self) -> None:
        self._refresh_sound_button()
        self.switch_main_tab(self.current_main_tab)
        self.apply_language()
        self._refresh_action_button_styles()
        self._refresh_input_button_styles()
        self._refresh_input_text_styles()
        self._apply_global_form_control_style()
        self._normalize_button_layout()
        self._restore_left_panel_state()
        QTimer.singleShot(UPDATE_CHECK_DELAY_MS, self.check_for_updates_silent)

    # â”€â”€ Translation helper â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def tr(self, key: str) -> str:
        return TEXTS[self.current_language][key]


    # â”€â”€ UI builders â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Model actions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Texture Studio callbacks â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Language â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ About dialog â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


def build_main_window_dependencies() -> MainWindowDependencies:
    """Build the dependency graph for the main application window."""
    return build_default_main_window_dependencies(
        _generate_region_model,
        _generate_region_project,
        _replace_region_in_project_model,
    )


def _generate_region_model(*args, **kwargs):
    from services.region_project_mesh import generate_region_model

    return generate_region_model(*args, **kwargs)


def _generate_region_project(*args, **kwargs):
    from services.region_project_generation import generate_region_project

    return generate_region_project(*args, **kwargs)


def _replace_region_in_project_model(*args, **kwargs):
    from services.region_project_model_assembler import replace_region_in_project_model

    return replace_region_in_project_model(*args, **kwargs)


def main() -> None:
    """Run Gitterburg when this legacy entry module is executed directly."""
    from app_version import APP_VERSION
    from application_bootstrap import exit_with_application

    exit_with_application(sys.argv, build_legacy_main_window, APP_VERSION)


def build_legacy_main_window():
    """Build the main window for the legacy direct-launch path."""
    return GitterburgApp(build_main_window_dependencies(), MainWindowInitialState())


if __name__ == "__main__":
    main()
