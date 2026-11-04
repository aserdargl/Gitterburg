"""Live render controls for the existing main viewport."""

from services.render_scheduler import request_plotter_render

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from services.window_size_state import bind_window_size_state
from services.render_preset_constants import (
    BUILT_IN_RENDER_BACKGROUNDS,
    DEFAULT_RENDER_BACKGROUND,
    RENDER_CONTROL_SLIDER_DEFAULTS,
)
from constants import (
    VEDO_COMPARE_ACTION_BUTTON_HEIGHT,
    VEDO_COMPARE_BUTTON_HEIGHT,
    VEDO_COMPARE_BUTTON_WIDTH,
    WINDOW_GEOMETRY_KEY_MAIN_RENDER_SETTINGS,
)

# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
from .main_render_settings_constants import (
    MAIN_RENDER_SETTINGS_HEADING,
    MAIN_RENDER_SETTINGS_HEIGHT,
    MAIN_RENDER_SETTINGS_WIDTH,
    MAIN_RENDER_SETTINGS_WINDOW_TITLE,
)
from .main_render_preview_state import MainRenderPreviewState
from .render_mesh_target import RenderMeshTarget
from .render_surface_normals import prepare_render_normals_async, restore_render_normals
from .window_screen_placement import move_window_to_screen_right

from .custom_widgets import _compute_display_color, _NoScrollSlider
from .button_styles import material_color_button_style

# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
from .compare_render_controls_mixin import CompareRenderControlsMixin
from .compare_camera_export_mixin import CompareCameraExportMixin
from .render_preset_controls_mixin import RenderPresetControlsMixin
from services.render_preset_repository import RenderPresetRepository


logger = logging.getLogger(__name__)

class MainRenderSettingsWindow(
    RenderPresetControlsMixin,
    CompareRenderControlsMixin,
    CompareCameraExportMixin,
    QWidget,
):
    """Control the existing main viewport without creating another renderer."""

    def __init__(self, owner, preset_repository: RenderPresetRepository):
        super().__init__(owner, Qt.WindowType.Window)
        self._owner = owner
        self._initialize_window()
        self._initialize_render_state()
        self._initialize_render_presets(preset_repository)
        self._build_settings_window()
        self._preview_state: MainRenderPreviewState | None = None

    def _initialize_window(self) -> None:
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setWindowTitle(MAIN_RENDER_SETTINGS_WINDOW_TITLE)
        self.resize(MAIN_RENDER_SETTINGS_WIDTH, MAIN_RENDER_SETTINGS_HEIGHT)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_MAIN_RENDER_SETTINGS)

    def _initialize_render_state(self) -> None:
        self._sync_material_color_from_owner()
        self._bg_preset = DEFAULT_RENDER_BACKGROUND
        self._custom_background_colors = None
        self._plotter = self._owner.plotter
        self._sync_render_target()
        self._axes_actor = getattr(self._owner, "render_settings_axes_actor", None)
        self._normal_bindings = {}
        self._use_pbr = False
        self._current_view = "iso"
        self._bg_buttons: dict[str, QPushButton] = {}

    def _build_settings_window(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self._build_ctrl_panel(*self._initial_control_values()))
        self._sync_mesh_capability_controls()
        root.addWidget(scroll)

    def _initial_control_values(self) -> tuple[int, int, int, int]:
        return self._owner._current_render_control_values()

    def _sync_render_target(self) -> None:
        meshes = list(getattr(self._owner, "current_region_vedo_meshes", []) or [])
        primary = getattr(self._owner, "current_vedo_mesh", None)
        self._render_meshes = meshes or ([primary] if primary is not None else [])
        self._supports_numbered_axes = bool(self._render_meshes)
        if not self._render_meshes:
            self._render_meshes = self._actor_mesh_targets()
        self._vedo_mesh = self._render_meshes[0] if self._render_meshes else None

    def _actor_mesh_targets(self) -> list[RenderMeshTarget]:
        actor = getattr(self._owner, "current_mesh_actor", None)
        mesh = getattr(self._owner, "current_mesh", None)
        if actor is None or mesh is None:
            return []
        bounds = tuple(float(value) for value in mesh.bounds)
        actors = list(getattr(self._owner, "current_region_mesh_actors", []) or [])
        if not actors:
            actors = [actor]
        return [RenderMeshTarget(item, bounds) for item in actors]

    def _sync_mesh_capability_controls(self) -> None:
        for button in (self._cb_axes, self._cb_planes):
            button.blockSignals(True)
            button.setEnabled(self._supports_numbered_axes)
            button.blockSignals(False)

    def refresh_target(self) -> None:
        """Reconnect controls after the main viewport replaces its actors."""
        self._sync_render_target()
        self._sync_mesh_capability_controls()
        if self._preview_state is not None:
            self._full_refresh()

    def _full_refresh(self) -> None:
        self._sync_render_target()
        if self._plotter is None or self._vedo_mesh is None:
            return
        prepare_render_normals_async(
            self._render_meshes, self._normal_bindings, self._owner, self._commit_full_refresh,
        )

    def _commit_full_refresh(self):
        if self._preview_state is None:
            return
        self._configure_main_renderer()
        self._apply_material()
        self._sync_axes_actor()
        self._add_lights()
        request_plotter_render(self._plotter)

    def _configure_main_renderer(self) -> None:
        renderer = self._plotter.renderer
        renderer.RemoveAllLights()
        renderer.SetAutomaticLightCreation(False)
        bottom, top = self._current_background_colors()
        renderer.GradientBackgroundOn()
        renderer.SetBackground(*bottom)
        renderer.SetBackground2(*top)

    def _apply_material(self) -> None:
        self._sync_material_color_from_owner()
        primary = self._vedo_mesh
        for mesh in self._render_meshes:
            self._vedo_mesh = mesh
            super()._apply_material()
            opacity = self._owner._actor_material_opacity_ratio(mesh.actor)
            mesh.actor.GetProperty().SetOpacity(opacity)
        self._vedo_mesh = primary

    def _sync_material_color_from_owner(self) -> None:
        color_provider = getattr(self._owner, "_current_material_render_color", None)
        if callable(color_provider):
            self._color = color_provider()
        else:
            self._color = _compute_display_color(
                self._owner.current_color,
                self._owner.current_tone,
            )
        button = getattr(self, "_render_color_button", None)
        if button is not None:
            button.setStyleSheet(material_color_button_style(self._color))

    def _pick_render_material_color(self) -> None:
        """Update the shared material color while retaining Render lighting."""
        selected = QColorDialog.getColor(
            QColor(self._owner.current_color), self, "Material Color",
        )
        if not selected.isValid():
            return
        self._owner.current_color = selected.name()
        self._owner._sync_material_color_controls()
        self._sync_material_color_from_owner()
        self._on_material()

    def _sync_axes_actor(self) -> None:
        if self._cb_axes.isChecked():
            self._replace_axes_actor()
            return
        self._remove_axes_actor()

    def _replace_axes_actor(self) -> None:
        self._remove_axes_actor()
        self._axes_actor = self._make_numbered_axes(
            self._vedo_mesh,
            self._cb_planes.isChecked(),
        )
        self._plotter.add(self._axes_actor)
        self._owner.render_settings_axes_actor = self._axes_actor

    def _remove_axes_actor(self) -> None:
        actors = (
            self._axes_actor,
            getattr(self._owner, "render_settings_axes_actor", None),
            getattr(self._owner, "current_axes_actor", None),
        )
        seen_actor_ids: set[int] = set()
        for actor in (candidate for candidate in actors if candidate is not None):
            if id(actor) in seen_actor_ids:
                continue
            seen_actor_ids.add(id(actor))
            self._remove_axis_actor(actor)
        self._axes_actor = None
        self._owner.render_settings_axes_actor = None
        self._owner.current_axes_actor = None

    def _remove_axis_actor(self, actor) -> None:
        try:
            self._plotter.remove(actor)
        except Exception:
            logger.debug('Previous axes cleanup failed', exc_info=True)

    def _toggle_axes(self, state: bool) -> None:
        if state:
            self._replace_axes_actor()
        else:
            self._remove_axes_actor()
        request_plotter_render(self._plotter)

    def _toggle_axis_planes(self, _state: bool) -> None:
        if not self._cb_axes.isChecked():
            return
        self._replace_axes_actor()
        request_plotter_render(self._plotter)

    def closeEvent(self, event) -> None:
        """Restore the main viewport before hiding temporary Render settings."""
        self._restore_preview_session()
        self._owner._set_render_settings_button_active(False)
        self.hide()
        event.accept()

    def showEvent(self, event) -> None:
        """Start temporary Render styling and align the settings window."""
        super().showEvent(event)
        self._start_preview_session()
        move_window_to_screen_right(self, self._owner)

    def _start_preview_session(self) -> None:
        if self._preview_state is not None:
            return
        self._preview_state = MainRenderPreviewState.capture(self._owner)
        self._full_refresh()

    def _restore_preview_session(self) -> None:
        if self._preview_state is None:
            return
        self._owner.cancel_background_key("render-normals")
        self._remove_axes_actor()
        restore_render_normals(self._normal_bindings)
        self._preview_state.restore(self._owner)
        self._preview_state = None

    # â”€â”€ Control panel â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _build_ctrl_panel(self, roughness, metallic, light_azimuth, light_elevation) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(260)
        panel.setStyleSheet(
            "QWidget { background: #F6F2E8; }"
            "QLabel { background: transparent; }"
        )
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(5)

        heading = QLabel(MAIN_RENDER_SETTINGS_HEADING)
        heading.setFixedHeight(25)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet(
            "font-size: 13px; font-weight: 800; color: #162514; "
            "background: #ECE5D2; border: 1px solid #C8B87A; border-radius: 5px; padding:0px;"
        )
        lay.addWidget(heading)

        # â”€â”€ Color â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # â”€â”€ View â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # â”€â”€ Background â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        bg_box = QGroupBox("Background")
        bg_box.setStyleSheet(self._group_style())
        bg_grid = QGridLayout(bg_box)
        bg_grid.setContentsMargins(8, 10, 8, 8)
        bg_grid.setHorizontalSpacing(5)
        bg_grid.setVerticalSpacing(5)
        bg_names = list(BUILT_IN_RENDER_BACKGROUNDS)
        for index, name in enumerate(bg_names):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(name == self._bg_preset)
            btn.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
            btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
            btn.clicked.connect(lambda _, n=name: self._apply_bg_preset(n))
            self._bg_buttons[name] = btn
            bg_grid.addWidget(btn, index // 2, index % 2)
        self._add_render_preset_controls(bg_grid, len(bg_names))
        lay.addWidget(bg_box)

        # â”€â”€ Presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        mat_box = QGroupBox("Material")
        mat_box.setStyleSheet(self._group_style())
        mat_grid = QGridLayout(mat_box)
        mat_grid.setContentsMargins(8, 10, 8, 8)
        mat_grid.setHorizontalSpacing(6)
        mat_grid.setVerticalSpacing(4)
        self._render_color_button = QPushButton("Color")
        self._render_color_button.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
        self._render_color_button.setToolTip("Choose material color")
        self._render_color_button.clicked.connect(self._pick_render_material_color)
        self._render_color_button.setStyleSheet(material_color_button_style(self._color))
        mat_grid.addWidget(self._render_color_button, 5, 0, 1, 2)
        defaults = RENDER_CONTROL_SLIDER_DEFAULTS
        self._sl_shadow   = self._make_slider(0, 100, defaults["shadow"], self._on_shadow,   mat_grid, 0, "Contrast")
        self._sl_ambient  = self._make_slider(0, 200, defaults["ambient"], self._on_material, mat_grid, 1, "Ambient")
        self._sl_diffuse  = self._make_slider(0, 220, defaults["diffuse"], self._on_material, mat_grid, 2, "Diffuse")
        self._sl_specular = self._make_slider(0, 250, defaults["specular"], self._on_material, mat_grid, 3, "Specular")
        self._sl_spec_pow = self._make_slider(1, 300, defaults["specular_power"], self._on_material, mat_grid, 4, "Sharpness")
        lay.addWidget(mat_box)

        # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        light_box = QGroupBox("Lighting")
        light_box.setStyleSheet(self._group_style())
        light_grid = QGridLayout(light_box)
        light_grid.setContentsMargins(8, 10, 8, 8)
        light_grid.setHorizontalSpacing(6)
        light_grid.setVerticalSpacing(4)
        self._sl_key_int  = self._make_slider(0, 500, defaults["key_intensity"], self._on_lights, light_grid, 0, "Key")
        self._sl_fill_int = self._make_slider(0, 500, defaults["fill_intensity"], self._on_lights, light_grid, 1, "Fill")
        self._sl_rim_int  = self._make_slider(0, 500, defaults["rim_intensity"], self._on_lights, light_grid, 2, "Rim")
        self._sl_key_az   = self._make_slider(-180, 180, light_azimuth,   self._on_lights, light_grid, 3, "Key Az")
        self._sl_key_el   = self._make_slider(-90,   90, light_elevation, self._on_lights, light_grid, 4, "Key El")
        lay.addWidget(light_box)

        # â”€â”€ Toggles â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        toggle_box = QGroupBox("Toggles")
        toggle_box.setStyleSheet(self._group_style())
        toggle_grid = QGridLayout(toggle_box)
        toggle_grid.setContentsMargins(8, 10, 8, 8)
        toggle_grid.setHorizontalSpacing(5)
        toggle_grid.setVerticalSpacing(5)

        self._cb_axes = self._make_toggle_button("Axes", False)
        self._cb_axes.setChecked(False)
        self._cb_axes.toggled.connect(self._toggle_axes)

        self._cb_planes = self._make_toggle_button("Planes", False)
        self._cb_planes.setChecked(False)
        self._cb_planes.toggled.connect(self._toggle_axis_planes)

        self._cb_ortho = self._make_toggle_button("Ortho", True)
        self._cb_ortho.setChecked(True)
        self._cb_ortho.toggled.connect(self._toggle_projection)

        for index, btn in enumerate([
            self._cb_axes, self._cb_planes, self._cb_ortho,
        ]):
            toggle_grid.addWidget(btn, index // 3, index % 3)
        lay.addWidget(toggle_box)

        bottom_grid = QGridLayout()
        bottom_grid.setContentsMargins(0, 0, 0, 0)
        bottom_grid.setSpacing(4)

        reset_button = QPushButton("Reset")
        reset_button.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_ACTION_BUTTON_HEIGHT)
        reset_button.setStyleSheet(self._solid_button_style("#3B5323", "#4A6329", "#2A3C18", "#F6F1D8"))
        reset_button.clicked.connect(self._reset_defaults)

        save_btn = QPushButton("Save PNG")
        save_btn.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_ACTION_BUTTON_HEIGHT)
        save_btn.setStyleSheet(self._solid_button_style("#2C5282", "#3A6DB5", "#1A3A6A", "#FFFFFF"))
        save_btn.clicked.connect(self._save_figure)

        bottom_grid.addWidget(reset_button, 0, 0)
        bottom_grid.addWidget(save_btn, 0, 1)
        lay.addLayout(bottom_grid)
        lay.addStretch(1)
        self._restore_active_render_preset()
        return panel

    # â”€â”€ Style helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @staticmethod
    def _group_style() -> str:
        return (
            "QGroupBox { font-weight:700; font-size:11px; color:#2A3C18; "
            "border:1px solid #D0BF83; border-radius:5px; margin-top:6px; background:#FFFCF3; }"
            "QGroupBox::title { subcontrol-origin:margin; left:8px; padding:0px 3px; background:#FFFCF3; }"
        )

    @staticmethod
    def _bg_btn_style(active: bool) -> str:
        if active:
            return (
                "QPushButton { background:#3B5323; color:#F6F1D8; font-weight:700; "
                "border-radius:5px; border:1px solid #2A3C18; padding:0px; font-size:10px; }"
                "QPushButton:pressed { padding:0px; }"
            )
        return (
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:10px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:pressed { padding:0px; background:#DCE5F3; }"
        )

    @staticmethod
    def _command_button_style() -> str:
        return (
            "QPushButton { background:#FFFFFF; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:10px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:pressed { background:#D4DCF0; padding:0px; }"
        )

    @staticmethod
    def _solid_button_style(bg: str, hover: str, pressed: str, fg: str) -> str:
        return (
            f"QPushButton {{ background:{bg}; color:{fg}; font-weight:700; "
            "border-radius:5px; border:1px solid rgba(0,0,0,0.28); padding:0px; font-size:11px; }}"
            f"QPushButton:hover {{ background:{hover}; }}"
            f"QPushButton:pressed {{ background:{pressed}; padding:0px; }}"
        )

    @staticmethod
    def _make_slider(lo, hi, val, callback, grid, row, label):
        lbl = QLabel(label)
        lbl.setStyleSheet("font-size:10px; color:#2A3C18;")
        slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        slider.setFixedHeight(16)
        slider.setMinimumWidth(145)
        slider.valueChanged.connect(callback)
        grid.addWidget(lbl, row, 0)
        grid.addWidget(slider, row, 1)
        return slider

    @staticmethod
    def _make_toggle_button(text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
        btn.setStyleSheet(
            "QPushButton { background:#A83A2E; color:white; font-weight:700; "
            "border-radius:5px; border:1px solid #76251D; padding:0px; font-size:10px; }"
            "QPushButton:hover { border:1px solid #5F1D17; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return btn

    @staticmethod
    def _make_preset_button(text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
        btn.setStyleSheet(
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:11px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return btn

    # â”€â”€ Preset definitions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Rendering â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Slots â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Camera â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Reset â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Axes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Utilities â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
