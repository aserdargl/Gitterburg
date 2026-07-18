from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from constants import (
    DEFAULT_RUST_ACCELERATION_ENABLED,
    INPUT_PANEL_DEFAULT_WIDTH,
    MESH_AXIS_MIN_POINTS,
    MESH_QUALITY_MAX_POINTS,
    MODEL_CAD_PREVIEW_POINT_BUDGET,
    MODEL_COLOR,
    MODEL_LIVE_PREVIEW_POINT_BUDGET,
    MODEL_PREVIEW_POINT_BUDGET,
)
from ui_components.main_window_state_constants import (
    DEFAULT_ABOUT_MUSIC_INDEX,
    DEFAULT_ACTION_BUTTON_FONT_SIZE,
    DEFAULT_CAD_LIVE_PREVIEW_MESH_POINTS,
    DEFAULT_CURRENT_LIGHTING,
    DEFAULT_CURRENT_TONE,
    DEFAULT_DESIGNER_RENDER_ENABLED,
    DEFAULT_GENERATION_COUNTER,
    DEFAULT_MAIN_TAB,
    DEFAULT_INPUT_BUTTON_FONT_SIZE,
    DEFAULT_INPUT_TEXT_FONT_SIZE,
    DEFAULT_LANGUAGE,
    DEFAULT_MAIN_TAB_FONT_SIZE,
    DEFAULT_MERGE_BUTTON_FONT_SIZE,
    DEFAULT_MESH_QUALITY_MID_POINTS,
    DEFAULT_MUSIC_INDEX,
    DEFAULT_PERFORMANCE_PROFILE,
    DEFAULT_PREVIEW_MESH_POINTS,
    DEFAULT_SECTION_AXIS,
    DEFAULT_SECTION_CAP_COLOR,
    DEFAULT_SECTION_SOLID_VIEW_ENABLED,
    DEFAULT_SUB_TAB_FONT_SIZE,
)
from ui_components.render_style_constants import (
    SCALAR_BAR_DEFAULT_TITLE,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_OPACITY,
)


@dataclass(frozen=True)
class MainWindowInitialState:
    """Holds default state values for a new main window."""

    current_language: str = DEFAULT_LANGUAGE
    current_color: str = MODEL_COLOR
    current_tone: int = DEFAULT_CURRENT_TONE
    current_lighting: int = DEFAULT_CURRENT_LIGHTING
    section_axis: str = DEFAULT_SECTION_AXIS
    section_solid_view_enabled: bool = DEFAULT_SECTION_SOLID_VIEW_ENABLED
    section_cap_color: str = DEFAULT_SECTION_CAP_COLOR
    preview_mesh_points: int = DEFAULT_PREVIEW_MESH_POINTS
    preview_point_budget: int = MODEL_PREVIEW_POINT_BUDGET
    live_preview_point_budget: int = MODEL_LIVE_PREVIEW_POINT_BUDGET
    cad_live_preview_mesh_points: int = DEFAULT_CAD_LIVE_PREVIEW_MESH_POINTS
    cad_live_preview_point_budget: int = MODEL_CAD_PREVIEW_POINT_BUDGET
    mesh_quality_min_points: int = MESH_AXIS_MIN_POINTS
    mesh_quality_mid_points: int = DEFAULT_MESH_QUALITY_MID_POINTS
    mesh_quality_max_points: int = MESH_QUALITY_MAX_POINTS
    performance_profile: str = DEFAULT_PERFORMANCE_PROFILE
    rust_acceleration_enabled: bool = DEFAULT_RUST_ACCELERATION_ENABLED
    input_panel_width_px: int = INPUT_PANEL_DEFAULT_WIDTH
    main_tab_font_size: int = DEFAULT_MAIN_TAB_FONT_SIZE
    sub_tab_font_size: int = DEFAULT_SUB_TAB_FONT_SIZE
    action_button_font_size: int = DEFAULT_ACTION_BUTTON_FONT_SIZE
    input_button_font_size: int = DEFAULT_INPUT_BUTTON_FONT_SIZE
    input_text_font_size: int = DEFAULT_INPUT_TEXT_FONT_SIZE
    merge_button_font_size: int = DEFAULT_MERGE_BUTTON_FONT_SIZE
    generation_counter: int = DEFAULT_GENERATION_COUNTER
    music_index: int = DEFAULT_MUSIC_INDEX
    about_music_index: int = DEFAULT_ABOUT_MUSIC_INDEX
    current_main_tab: str = DEFAULT_MAIN_TAB


def apply_main_window_initial_state(window: Any, state: MainWindowInitialState, app_version: str) -> None:
    """Apply fresh initial state values to a main window instance."""
    _apply_identity_state(window, state)
    _apply_input_collections(window)
    _apply_model_state(window, state)
    _apply_render_state(window, state)
    _apply_project_state(window)
    _apply_preview_state(window, state)
    _apply_layout_state(window, state)
    _apply_generation_state(window, state, app_version)
    _apply_audio_state(window, state)


def _apply_identity_state(window: Any, state: MainWindowInitialState) -> None:
    window.current_language = state.current_language


def _apply_input_collections(window: Any) -> None:
    window.inputs = {}
    window.input_meta = {}
    window.dynamic_labels = {}
    window.tab_buttons = []
    window.page_meta = {}


def _apply_model_state(window: Any, state: MainWindowInitialState) -> None:
    from services.texture.history import TextureGeometryHistory

    window.current_model = None
    window.current_mesh = None
    window.current_mesh_actor = None
    window.current_vedo_mesh = None
    window.current_axes_actor = None
    window.current_trap_overlay_actor = None
    window.selection_controller = None
    window.texture_history = TextureGeometryHistory()
    window.texture_preview_source_mesh = None
    window._texture_preview_rendering = False
    window.current_color = state.current_color


def _apply_render_state(window: Any, state: MainWindowInitialState) -> None:
    window.current_tone = state.current_tone
    window.current_lighting = state.current_lighting
    window.designer_render_enabled = DEFAULT_DESIGNER_RENDER_ENABLED
    window.section_enabled = False
    window.section_axis = state.section_axis
    window.section_position = 0
    window.section_cap_enabled = state.section_solid_view_enabled
    window.section_cap_color = state.section_cap_color
    window.gradient_enabled = False
    window.csa_enabled = False
    window.field_view_enabled = False
    window.scalar_bar_title = SCALAR_BAR_DEFAULT_TITLE
    window.surface_mesh_edges_enabled = True
    window.surface_mesh_edge_color = SURFACE_MESH_EDGE_COLOR
    window.surface_mesh_edge_opacity = SURFACE_MESH_EDGE_OPACITY


def _apply_project_state(window: Any) -> None:
    window.key_light = None
    window.fill_lights = []
    window.compare_windows = []
    window.appearance_dialog = None
    window.current_project_path = None
    window.imported_geometry = None
    window.imported_geometry_boundary_label = None


def _apply_preview_state(window: Any, state: MainWindowInitialState) -> None:
    window.live_preview_mode = None
    window._live_preview_reset_pending = set()
    window.global_toolbar_expanded = False
    window.preview_mesh_points = state.preview_mesh_points
    window.preview_point_budget = state.preview_point_budget
    window.live_preview_point_budget = state.live_preview_point_budget
    window.cad_live_preview_mesh_points = state.cad_live_preview_mesh_points
    window.cad_live_preview_point_budget = state.cad_live_preview_point_budget
    window.visual_preview_active = False
    window._live_preview_lightweight_active = False


def _apply_layout_state(window: Any, state: MainWindowInitialState) -> None:
    window.mesh_quality_min_points = state.mesh_quality_min_points
    window.mesh_quality_mid_points = state.mesh_quality_mid_points
    window.mesh_quality_max_points = state.mesh_quality_max_points
    window.coordinate_systems = {}
    window.input_panel_width_px = state.input_panel_width_px
    window._manual_input_panel_width_by_mode = {}
    window.main_tab_font_size = state.main_tab_font_size
    window.sub_tab_font_size = state.sub_tab_font_size
    window.action_button_font_size = state.action_button_font_size
    window.input_button_font_size = state.input_button_font_size
    window.input_text_font_size = state.input_text_font_size
    window.merge_button_font_size = state.merge_button_font_size


def _apply_generation_state(window: Any, state: MainWindowInitialState, app_version: str) -> None:
    window.performance_profile = state.performance_profile
    window.rust_acceleration_enabled = state.rust_acceleration_enabled
    window._generation_counter = state.generation_counter
    window._app_version = app_version


def _apply_audio_state(window: Any, state: MainWindowInitialState) -> None:
    window.music_enabled = False
    window._music_tracks = []
    window._about_tracks = []
    window._music_index = state.music_index
    window._about_music_index = state.about_music_index
    window._about_music_active = False
    window.text_selection_enabled = False
