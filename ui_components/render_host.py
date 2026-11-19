"""Typing-only views of the existing render host; ownership stays in the app.

Optional members may be absent on partial hosts, lazily created, cleared, or
None after viewport failure. Optional does not mean every consumer accepts None:
existing guards and initialization order remain the runtime contract. Any marks
opaque VTK/mesh/controller integrations, not a new implementation or wrapper.
Methods supplied by the three render consumers themselves are excluded.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from PySide6.QtWidgets import QLabel, QPushButton, QSlider, QWidget
    from vedo import Plotter
    from services.model_entities import GeneratedModel
    from services.surface_interaction_controller import SurfaceInteractionController
    from services.texture.selection import SelectionController
    from services.solid_surface_reference import SolidSurfaceReference
    from ui_components.feature_workbench import FeatureWorkbench
    from ui_components.origin_reference_scene import OriginReferenceScene
    from ui_components.topology_workspace import TopologyWorkspace


class RenderViewportHost(Protocol):
    """Lazy viewport access supplied by MainWindowLayoutMixin."""

    _initialize_preview_viewport: Callable[[], None] | None
    origin_reference_scene: OriginReferenceScene | None
    plotter: Plotter | None
    preview_interactor: Any | None
    preview_vtk_widget: QWidget | None


class RenderModelHost(Protocol):
    """Model and mode state supplied at startup and generation."""

    _periodic_bounds_only: bool | None
    current_import_overlay_info: dict | None
    current_main_tab: str
    current_mesh: Any | None
    current_mesh_parts: Sequence[Any] | None
    current_mode: str
    current_model: GeneratedModel | None
    current_solid_mesh: Any | None


class RenderActorHost(Protocol):
    """Mutable scene actors and render bookkeeping, initially absent or None."""

    _prepared_scalar_arrays: dict | None
    _scalar_arrays_committing: bool | None
    _prepared_wall_layers: dict | None
    _prepared_region_parts: Any | None
    _prepared_cell_colors: Any | None
    _region_render_committing: bool | None
    _rendered_display_mesh_id: int | None
    _solid_volume_color_mesh_id: int | None
    _surface_actor_base_opacities: dict[Any, Any] | None
    current_axes_actor: Any | None
    current_mesh_actor: Any | None
    current_region_mesh_actors: list[Any] | None
    current_region_vedo_meshes: list[Any] | None
    current_scalar_actor: Any | None
    current_scalarbar_actor: Any | None
    current_section_cap_actor: Any | None
    current_section_volume_edges_actor: Any | None
    current_vedo_mesh: Any | None


class RenderDisplayHost(Protocol):
    """Display values supplied by initial state and appearance controls."""

    _advanced_brick_color: Callable[[], str] | None
    csa_enabled: bool
    current_color: str
    current_lighting: int
    designer_render_enabled: bool
    field_view_enabled: bool
    gradient_enabled: bool
    multiple_selection_highlight_enabled: bool | None
    multiple_selected_index: int | None
    material_opacity: float
    scalar_bar_precision: int
    surface_mesh_edge_color: str
    surface_mesh_edge_opacity: float
    surface_mesh_edges_enabled: bool


class RenderControlsHost(Protocol):
    """Layout controls; optional widgets can be unbuilt on partial hosts."""

    axis_view_buttons: dict[str, QPushButton] | None
    csa_button: QPushButton | None
    field_view_button: QPushButton | None
    gradient_button: QPushButton | None
    light_az_slider: QSlider | None
    light_el_slider: QSlider | None
    preview_hint: QLabel | None
    status: QLabel
    surface_mesh_edge_buttons: list[QPushButton] | None
    surface_select_button: QPushButton | None
    view_buttons: dict[str, QPushButton] | None
    viewport_view_buttons: dict[str, QPushButton] | None


class RenderInteractionHost(Protocol):
    """Optional controllers, selection and workspace integrations."""

    _texture_preview_rendering: bool
    custom_camera_views: dict[Any, Any] | None
    feature_workbench: FeatureWorkbench | None
    selected_surface_actor: Any | None
    selected_surface_mesh: Any | None
    selected_surface_reference: SolidSurfaceReference | None
    selection_controller: SelectionController | None
    surface_interaction_controller: SurfaceInteractionController | None
    topology_workspace: TopologyWorkspace | None


class RenderSectionHost(Protocol):
    """Section state, interaction bookkeeping and optional preview lights."""

    _pending_section_area_request: Any | None
    _section_clipping_planes: dict[Any, Any] | None
    _section_interaction_active: bool | None
    fill_lights: list[Any] | None
    key_light: Any | None
    section_area: float | None
    section_area_is_exact: bool | None
    section_axis: str
    section_cap_color: str
    section_cap_enabled: bool
    section_enabled: bool
    section_position: int


class RenderScalarCacheHost(Protocol):
    """Lazily populated scalar caches; existing getattr defaults remain."""

    _csa_profile_cache: Any | None
    _scalar_field_cached_key: Any | None
    _scalar_field_cached_value: Any | None
    _scalar_overlay_batch_cached_value: Any | None
    _scalar_volume_range_cache: Any | None


class RenderPolicyHost(Protocol):
    """Material/scalar policy hooks supplied by other host mixins."""

    _active_scalar_cmap: Callable[[], list[str]]
    _active_scalar_overlay_mode: Callable[[], str]
    _apply_scalar_bar_font_style: Callable[[Any], None]
    _current_material_render_color: Callable[[], str]
    _scalar_overlay_enabled: Callable[[], bool]
    _schedule_section_area_update: Callable[[Any, Any], None] | None

    def _build_pyvista_mesh(self, model: GeneratedModel, allow_periodic: bool = True) -> None: ...
    def submit_background(self, key, fn, on_done, **kwargs) -> int: ...
    def cancel_background_key(self, key) -> None: ...
    def _sync_material_color_controls(self, render_color: str | None = None) -> None: ...
