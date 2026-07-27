"""Live render controls for the existing main viewport."""

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from services.window_size_state import bind_window_size_state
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
from .window_screen_placement import move_window_to_screen_right

from .custom_widgets import _compute_display_color, _NoScrollSlider

# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}


from .compare_render_controls_mixin import CompareRenderControlsMixin
from .compare_camera_export_mixin import CompareCameraExportMixin

class MainRenderSettingsWindow(CompareRenderControlsMixin, CompareCameraExportMixin, QWidget):
    """Control the existing main viewport without creating another renderer."""

    def __init__(self, owner):
        super().__init__(owner, Qt.WindowType.Window)
        self._owner = owner
        self._initialize_window()
        self._initialize_model_state()
        self._initialize_render_state()
        self._build_settings_window()
        self._preview_state: MainRenderPreviewState | None = None

    def _initialize_window(self) -> None:
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setWindowTitle(MAIN_RENDER_SETTINGS_WINDOW_TITLE)
        self.resize(MAIN_RENDER_SETTINGS_WIDTH, MAIN_RENDER_SETTINGS_HEIGHT)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_MAIN_RENDER_SETTINGS)

    def _initialize_model_state(self) -> None:
        model = self._owner.current_model
        self._visualization_field = getattr(model, "visualization_field", None)
        self._visualization_label = getattr(model, "visualization_label", None) or "Field"

    def _initialize_render_state(self) -> None:
        self._color = _compute_display_color(self._owner.current_color, self._owner.current_tone)
        self._bg_preset = "Studio"
        self._plotter = self._owner.plotter
        self._sync_render_target()
        self._axes_actor = getattr(self._owner, "render_settings_axes_actor", None)
        self._use_pbr = False
        self._current_view = "iso"
        self._active_preset = "studio"
        self._preset_buttons = {}
        self._bg_buttons: dict[str, QPushButton] = {}
        self._sync_scalar_state()

    def _build_settings_window(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self._build_ctrl_panel(*self._initial_control_values()))
        self._sync_mesh_capability_controls()
        self._sync_scalar_buttons()
        root.addWidget(scroll)

    def _initial_control_values(self) -> tuple[int, int, int, int]:
        return (
            self._owner.roughness_slider.value(),
            self._owner.metallic_slider.value(),
            self._owner.light_az_slider.value(),
            self._owner.light_el_slider.value(),
        )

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
        return [RenderMeshTarget(actor, bounds)]

    def _sync_mesh_capability_controls(self) -> None:
        for button in (self._cb_axes, self._cb_planes):
            button.blockSignals(True)
            button.setEnabled(self._supports_numbered_axes)
            button.blockSignals(False)

    def _sync_scalar_state(self) -> None:
        self._gradient_enabled = bool(getattr(self._owner, "gradient_enabled", False))
        self._field_enabled = bool(getattr(self._owner, "field_view_enabled", False))

    def refresh_target(self) -> None:
        """Reconnect controls after the main viewport replaces its actors."""
        self._initialize_model_state()
        self._sync_render_target()
        self._sync_mesh_capability_controls()
        if self._preview_state is not None:
            self._full_refresh()

    def _full_refresh(self) -> None:
        self._sync_render_target()
        self._sync_scalar_state()
        if self._plotter is None or self._vedo_mesh is None:
            return
        self._configure_main_renderer()
        self._apply_material()
        self._apply_edge_visibility(self._cb_edges.isChecked())
        self._sync_axes_actor()
        self._add_lights()
        self._plotter.render()

    def _configure_main_renderer(self) -> None:
        renderer = self._plotter.renderer
        renderer.RemoveAllLights()
        renderer.SetAutomaticLightCreation(False)
        if self._active_preset == "publication":
            renderer.GradientBackgroundOff()
            renderer.SetBackground(1.0, 1.0, 1.0)
            return
        bottom, top = _BG_PRESETS.get(self._bg_preset, _BG_PRESETS["Studio"])
        renderer.GradientBackgroundOn()
        renderer.SetBackground(*bottom)
        renderer.SetBackground2(*top)

    def _apply_material(self) -> None:
        primary = self._vedo_mesh
        for mesh in self._render_meshes:
            self._vedo_mesh = mesh
            super()._apply_material()
        self._vedo_mesh = primary

    def _apply_edge_visibility(self, show: bool) -> None:
        primary = self._vedo_mesh
        for mesh in self._render_meshes:
            self._vedo_mesh = mesh
            super()._apply_edge_visibility(show)
        self._vedo_mesh = primary
        self._owner.surface_mesh_edges_enabled = bool(show)

    def _sync_axes_actor(self) -> None:
        self._set_orientation_axes_visible(self._cb_axes.isChecked())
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
            pass

    def _set_orientation_axes_visible(self, visible: bool) -> None:
        widget = getattr(self._owner, "orientation_widget", None)
        if widget is not None:
            widget.SetEnabled(int(visible))

    def _toggle_axes(self, state: bool) -> None:
        self._set_orientation_axes_visible(state)
        if state:
            self._replace_axes_actor()
        else:
            self._remove_axes_actor()
        self._plotter.render()

    def _toggle_axis_planes(self, _state: bool) -> None:
        if not self._cb_axes.isChecked():
            return
        self._replace_axes_actor()
        self._plotter.render()

    def _toggle_gradient(self, checked: bool) -> None:
        self._owner.toggle_gradient_overlay(bool(checked))
        QTimer.singleShot(0, self._sync_after_scalar_change)

    def _toggle_field(self, checked: bool) -> None:
        self._owner.toggle_field_view_overlay(bool(checked))
        QTimer.singleShot(0, self._sync_after_scalar_change)

    def _sync_after_scalar_change(self) -> None:
        self._sync_scalar_state()
        self._sync_render_target()
        self._sync_scalar_buttons()

    def _sync_scalar_buttons(self) -> None:
        for button, checked in (
            (self._cb_gradient, self._gradient_enabled),
            (self._cb_field, self._field_enabled),
        ):
            button.blockSignals(True)
            button.setChecked(checked)
            button.blockSignals(False)

    def closeEvent(self, event) -> None:
        """Restore the main viewport before hiding temporary Render settings."""
        self._restore_preview_session()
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
        self._remove_axes_actor()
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
        bg_names = list(_BG_PRESETS.keys())
        for index, name in enumerate(bg_names):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(name == self._bg_preset)
            btn.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
            btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
            btn.clicked.connect(lambda _, n=name: self._apply_bg_preset(n))
            self._bg_buttons[name] = btn
            bg_grid.addWidget(btn, index // 2, index % 2)
        lay.addWidget(bg_box)

        # â”€â”€ Presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        preset_box = QGroupBox("Lighting Preset")
        preset_box.setStyleSheet(self._group_style())
        preset_grid = QGridLayout(preset_box)
        preset_grid.setContentsMargins(8, 10, 8, 8)
        preset_grid.setHorizontalSpacing(5)
        preset_grid.setVerticalSpacing(5)
        preset_defs = [
            ("Clean", "clean"),
            ("Studio", "studio"),
            ("Inspect", "inspect"),
            ("Drama", "drama"),
            ("Publish", "publication"),
        ]
        for index, (label, preset) in enumerate(preset_defs):
            button = self._make_preset_button(label, preset == self._active_preset)
            button.clicked.connect(lambda _, p=preset: self._apply_preset(p))
            self._preset_buttons[preset] = button
            preset_grid.addWidget(button, index // 2, index % 2)
        lay.addWidget(preset_box)

        # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        mat_box = QGroupBox("Material")
        mat_box.setStyleSheet(self._group_style())
        mat_grid = QGridLayout(mat_box)
        mat_grid.setContentsMargins(8, 10, 8, 8)
        mat_grid.setHorizontalSpacing(6)
        mat_grid.setVerticalSpacing(4)
        self._sl_shadow   = self._make_slider(0, 100,  18, self._on_shadow,   mat_grid, 0, "Contrast")
        self._sl_ambient  = self._make_slider(0, 200, 115, self._on_material, mat_grid, 1, "Ambient")
        self._sl_diffuse  = self._make_slider(0, 220, 110, self._on_material, mat_grid, 2, "Diffuse")
        self._sl_specular = self._make_slider(0, 250,  35, self._on_material, mat_grid, 3, "Specular")
        self._sl_spec_pow = self._make_slider(1, 300,  55, self._on_material, mat_grid, 4, "Sharpness")
        lay.addWidget(mat_box)

        # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        light_box = QGroupBox("Lighting")
        light_box.setStyleSheet(self._group_style())
        light_grid = QGridLayout(light_box)
        light_grid.setContentsMargins(8, 10, 8, 8)
        light_grid.setHorizontalSpacing(6)
        light_grid.setVerticalSpacing(4)
        self._sl_key_int  = self._make_slider(0, 500, 180, self._on_lights, light_grid, 0, "Key")
        self._sl_fill_int = self._make_slider(0, 500, 155, self._on_lights, light_grid, 1, "Fill")
        self._sl_rim_int  = self._make_slider(0, 500,  80, self._on_lights, light_grid, 2, "Rim")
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

        self._cb_edges = self._make_toggle_button("Edges", False)
        self._cb_edges.setChecked(False)
        self._cb_edges.toggled.connect(self._toggle_edges)

        self._cb_planes = self._make_toggle_button("Planes", False)
        self._cb_planes.setChecked(False)
        self._cb_planes.toggled.connect(self._toggle_axis_planes)

        self._cb_ortho = self._make_toggle_button("Ortho", True)
        self._cb_ortho.setChecked(True)
        self._cb_ortho.toggled.connect(self._toggle_projection)

        self._cb_gradient = self._make_toggle_button("Gradient", False)
        self._cb_gradient.setToolTip("Color the Vedo mesh by the generated scalar/gradient field.")
        self._cb_gradient.setEnabled(self._has_scalar_field())
        self._cb_gradient.toggled.connect(self._toggle_gradient)

        self._cb_field = self._make_toggle_button("Field", False)
        self._cb_field.setToolTip("Show the model field colors in the Vedo renderer.")
        self._cb_field.setEnabled(self._has_scalar_field())
        self._cb_field.toggled.connect(self._toggle_field)

        for index, btn in enumerate([
            self._cb_axes, self._cb_edges, self._cb_planes,
            self._cb_ortho,
            self._cb_gradient, self._cb_field,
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

    def _has_scalar_field(self) -> bool:
        field = self._visualization_field
        if field is None:
            return False
        if isinstance(field, np.ndarray):
            finite = field[np.isfinite(field)]
            return finite.size > 0 and float(np.max(finite) - np.min(finite)) > 1e-9
        return False

    @staticmethod
    def _engineering_gradient_cmap() -> list[str]:
        return ["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"]

    @staticmethod
    def _field_view_cmap() -> list[str]:
        return ["#2446A6", "#1AA3A3", "#4CAF50", "#FDD835", "#EF6C00", "#C62828"]

    def _active_scalar_cmap(self) -> list[str]:
        return self._field_view_cmap() if self._field_enabled else self._engineering_gradient_cmap()


    # â”€â”€ Preset definitions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Rendering â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Slots â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Camera â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Reset â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Axes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Utilities â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
