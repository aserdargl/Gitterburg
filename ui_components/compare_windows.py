import numpy as np
import vedo
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .custom_widgets import _compute_display_color, _NoScrollSlider

# ── Background gradient presets ────────────────────────────────────────────────
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}


class _VedoCompareWindow(QWidget):
    """Standalone Vedo preview with studio-quality lighting and ambient occlusion."""

    def __init__(
        self,
        title,
        vertices,
        faces,
        base_color,
        tone,
        roughness,
        metallic,
        light_azimuth,
        light_elevation,
        visualization_field=None,
        visualization_label=None,
        grid_min=None,
        grid_max=None,
        grid_shape=None,
    ):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(title)
        self.resize(1180, 760)

        self._vertices = vertices
        self._faces = faces
        self._visualization_field = visualization_field
        self._visualization_label = visualization_label or "Field"
        self._grid_min = grid_min
        self._grid_max = grid_max
        self._grid_shape = grid_shape
        self._color = _compute_display_color(base_color, tone)
        self._bg_preset = "Studio"
        self._vtk_widget = None
        self._plotter = None
        self._vedo_mesh = None
        self._axes_actor = None
        self._use_pbr = False
        self._current_view = "iso"
        self._active_preset = "studio"
        self._preset_buttons = {}
        self._bg_buttons: dict[str, QPushButton] = {}
        self._ssao_enabled = False
        self._gradient_enabled = False
        self._field_enabled = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.setStyleSheet("QSplitter::handle { background: #C8C0A0; }")
        root.addWidget(splitter)

        self._vtk_widget = QVTKRenderWindowInteractor(self)
        self._plotter = vedo.Plotter(qt_widget=self._vtk_widget, bg="white", interactive=False)
        splitter.addWidget(self._vtk_widget)
        splitter.addWidget(self._build_ctrl_panel(roughness, metallic, light_azimuth, light_elevation))
        splitter.setSizes([920, 260])

        self._full_refresh()

    # ── Control panel ──────────────────────────────────────────────────────────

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

        heading = QLabel("Vedo Preview")
        heading.setFixedHeight(25)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet(
            "font-size: 13px; font-weight: 800; color: #162514; "
            "background: #ECE5D2; border: 1px solid #C8B87A; border-radius: 5px; padding:0px;"
        )
        lay.addWidget(heading)

        # ── Color ──────────────────────────────────────────────────────────────
        color_box = QGroupBox("Color")
        color_box.setStyleSheet(self._group_style())
        color_grid = QGridLayout(color_box)
        color_grid.setContentsMargins(8, 10, 8, 8)
        color_grid.setHorizontalSpacing(6)
        color_grid.setVerticalSpacing(5)

        self._btn_mesh_color = QPushButton()
        self._btn_mesh_color.setFixedSize(60, 20)
        self._btn_mesh_color.clicked.connect(self._pick_mesh_color)
        self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")
        color_grid.addWidget(QLabel("Mesh"), 0, 0)
        color_grid.addWidget(self._btn_mesh_color, 0, 1)
        self._sl_opacity = self._make_slider(0, 100, 100, self._on_opacity, color_grid, 1, "Opacity")
        lay.addWidget(color_box)

        # ── View ───────────────────────────────────────────────────────────────
        view_box = QGroupBox("View")
        view_box.setStyleSheet(self._group_style())
        view_grid = QGridLayout(view_box)
        view_grid.setContentsMargins(8, 10, 8, 8)
        view_grid.setHorizontalSpacing(5)
        view_grid.setVerticalSpacing(5)
        for col, (label, view) in enumerate([("Front", "front"), ("Top", "top"), ("Right", "right"), ("Iso", "iso")]):
            btn = QPushButton(label)
            btn.setFixedSize(55, 25)
            btn.setStyleSheet(self._command_button_style())
            btn.clicked.connect(lambda _, v=view: self._set_view(v))
            view_grid.addWidget(btn, 0, col)
        lay.addWidget(view_box)

        # ── Background ─────────────────────────────────────────────────────────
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
            btn.setFixedSize(110, 25)
            btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
            btn.clicked.connect(lambda _, n=name: self._apply_bg_preset(n))
            self._bg_buttons[name] = btn
            bg_grid.addWidget(btn, index // 2, index % 2)
        lay.addWidget(bg_box)

        # ── Presets ────────────────────────────────────────────────────────────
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

        # ── Material ───────────────────────────────────────────────────────────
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

        # ── Lighting ───────────────────────────────────────────────────────────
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

        # ── Toggles ────────────────────────────────────────────────────────────
        toggle_box = QGroupBox("Toggles")
        toggle_box.setStyleSheet(self._group_style())
        toggle_grid = QGridLayout(toggle_box)
        toggle_grid.setContentsMargins(8, 10, 8, 8)
        toggle_grid.setHorizontalSpacing(5)
        toggle_grid.setVerticalSpacing(5)

        self._cb_smooth = self._make_toggle_button("Smooth", True)
        self._cb_smooth.setChecked(True)
        self._cb_smooth.toggled.connect(self._toggle_smooth_shading)

        self._cb_axes = self._make_toggle_button("Axes", True)
        self._cb_axes.setChecked(True)
        self._cb_axes.toggled.connect(self._toggle_axes)

        self._cb_edges = self._make_toggle_button("Edges", False)
        self._cb_edges.setChecked(False)
        self._cb_edges.toggled.connect(self._toggle_edges)

        self._cb_ao = self._make_toggle_button("AO", False)
        self._cb_ao.setChecked(False)
        self._cb_ao.toggled.connect(self._toggle_ao)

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
            self._cb_smooth, self._cb_axes, self._cb_edges,
            self._cb_ao, self._cb_planes, self._cb_ortho,
            self._cb_gradient, self._cb_field,
        ]):
            toggle_grid.addWidget(btn, index // 3, index % 3)
        lay.addWidget(toggle_box)

        bottom_grid = QGridLayout()
        bottom_grid.setContentsMargins(0, 0, 0, 0)
        bottom_grid.setSpacing(4)

        reset_button = QPushButton("Reset")
        reset_button.setFixedSize(115, 30)
        reset_button.setStyleSheet(self._solid_button_style("#3B5323", "#4A6329", "#2A3C18", "#F6F1D8"))
        reset_button.clicked.connect(self._reset_defaults)

        save_btn = QPushButton("Save PNG")
        save_btn.setFixedSize(115, 30)
        save_btn.setStyleSheet(self._solid_button_style("#2C5282", "#3A6DB5", "#1A3A6A", "#FFFFFF"))
        save_btn.clicked.connect(self._save_figure)

        bottom_grid.addWidget(reset_button, 0, 0)
        bottom_grid.addWidget(save_btn, 0, 1)
        lay.addLayout(bottom_grid)
        lay.addStretch(1)
        return panel

    # ── Style helpers ──────────────────────────────────────────────────────────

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
        btn.setFixedSize(75, 25)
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
        btn.setFixedSize(110, 25)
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
            return field.size > 0
        try:
            float(field)
            return True
        except Exception:
            return False

    @staticmethod
    def _engineering_gradient_cmap() -> list[str]:
        return ["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"]

    @staticmethod
    def _field_view_cmap() -> list[str]:
        return ["#2446A6", "#1AA3A3", "#4CAF50", "#FDD835", "#EF6C00", "#C62828"]

    def _active_scalar_cmap(self) -> list[str]:
        return self._field_view_cmap() if self._field_enabled else self._engineering_gradient_cmap()

    def _scalar_values_for_vertices(self) -> tuple[np.ndarray, float, float] | None:
        if not self._has_scalar_field():
            return None
        vertices = np.asarray(self._vertices, dtype=np.float32)
        field = self._visualization_field
        if isinstance(field, np.ndarray):
            values_array = np.asarray(field, dtype=np.float32)
            if values_array.ndim == 1 and len(values_array) == len(vertices):
                values = values_array
                finite_source = values_array[np.isfinite(values_array)]
            elif values_array.ndim == 3 and self._grid_min is not None and self._grid_max is not None and self._grid_shape is not None:
                grid_min = np.asarray(self._grid_min, dtype=np.float32)
                grid_max = np.asarray(self._grid_max, dtype=np.float32)
                grid_shape = np.asarray(self._grid_shape, dtype=np.int32)
                span = np.maximum(grid_max - grid_min, 1e-6)
                normalized = np.clip((vertices - grid_min) / span, 0.0, 1.0)
                indices = np.rint(normalized * np.maximum(grid_shape - 1, 1)).astype(np.int32)
                values = values_array[indices[:, 0], indices[:, 1], indices[:, 2]]
                finite_source = values_array[np.isfinite(values_array)]
            else:
                return None
            values = np.nan_to_num(values.astype(np.float32, copy=False), nan=0.0, posinf=0.0, neginf=0.0)
            vmin = float(np.min(finite_source)) if finite_source.size else float(np.min(values))
            vmax = float(np.max(finite_source)) if finite_source.size else float(np.max(values))
        else:
            scalar = float(field)
            values = np.full(len(vertices), scalar, dtype=np.float32)
            eps = max(abs(scalar) * 1e-6, 1e-6)
            vmin = scalar - eps
            vmax = scalar + eps
        if abs(vmax - vmin) <= 1e-9:
            eps = max(abs(vmax) * 1e-6, 1e-6)
            vmin -= eps
            vmax += eps
        return values, vmin, vmax

    # ── Preset definitions ─────────────────────────────────────────────────────

    @staticmethod
    def _preset_values(name: str) -> dict:
        presets = {
            "clean": {
                "shadow": 5,
                "ambient": 82, "diffuse": 62, "specular": 6,  "spec_pow": 18,
                "key": 60,  "fill": 210, "rim": 20,
                "key_az": -35, "key_el": 48,
            },
            "studio": {
                "shadow": 18,
                "ambient": 78, "diffuse": 80, "specular": 18, "spec_pow": 40,
                "key": 130, "fill": 110, "rim": 55,
                "key_az": -40, "key_el": 50,
            },
            "inspect": {
                "shadow": 8,
                "ambient": 90, "diffuse": 58, "specular": 8,  "spec_pow": 22,
                "key": 80,  "fill": 215, "rim": 30,
                "key_az": -30, "key_el": 52,
            },
            "drama": {
                "shadow": 72,
                "ambient": 28, "diffuse": 95, "specular": 52, "spec_pow": 90,
                "key": 220, "fill": 40,  "rim": 110,
                "key_az": -55, "key_el": 42,
            },
            "publication": {
                "shadow": 12,
                "ambient": 38, "diffuse": 88, "specular": 4, "spec_pow": 10,
                "key": 115, "fill": 50, "rim": 0,
                "key_az": -40, "key_el": 55,
            },
        }
        return presets.get(name, presets["studio"])

    def _apply_preset(self, name: str, render: bool = True) -> None:
        self._active_preset = name
        for preset, button in getattr(self, "_preset_buttons", {}).items():
            button.blockSignals(True)
            button.setChecked(preset == self._active_preset)
            button.blockSignals(False)

        values = self._preset_values(self._active_preset)
        for slider, key in [
            (self._sl_shadow,   "shadow"),
            (self._sl_ambient,  "ambient"),
            (self._sl_diffuse,  "diffuse"),
            (self._sl_specular, "specular"),
            (self._sl_spec_pow, "spec_pow"),
            (self._sl_key_int,  "key"),
            (self._sl_fill_int, "fill"),
            (self._sl_rim_int,  "rim"),
            (self._sl_key_az,   "key_az"),
            (self._sl_key_el,   "key_el"),
        ]:
            slider.blockSignals(True)
            slider.setValue(values[key])
            slider.blockSignals(False)

        if name == "publication":
            self._cb_ao.blockSignals(True)
            self._cb_ao.setChecked(False)
            self._cb_ao.blockSignals(False)

        if not render or self._plotter is None or self._vedo_mesh is None:
            return

        if name == "publication":
            renderer = self._plotter.renderer
            renderer.GradientBackgroundOff()
            renderer.SetBackground(1.0, 1.0, 1.0)
            self._apply_fxaa_only()
        else:
            bottom, top = _BG_PRESETS.get(self._bg_preset, _BG_PRESETS["Studio"])
            self._plotter.renderer.GradientBackgroundOn()
            self._plotter.renderer.SetBackground(*bottom)
            self._plotter.renderer.SetBackground2(*top)
            if getattr(self, "_cb_ao", None) and self._cb_ao.isChecked():
                self._setup_render_passes()
            else:
                self._apply_fxaa_only()
            self._apply_edge_visibility(getattr(self._cb_edges, "isChecked", lambda: False)())

        self._apply_material()
        self._plotter.renderer.RemoveAllLights()
        self._add_lights()
        self._plotter.render()

    def _apply_bg_preset(self, name: str) -> None:
        self._bg_preset = name
        for preset_name, btn in self._bg_buttons.items():
            btn.setStyleSheet(self._bg_btn_style(preset_name == name))
        if self._plotter is None:
            return
        bottom, top = _BG_PRESETS.get(name, _BG_PRESETS["Studio"])
        renderer = self._plotter.renderer
        renderer.GradientBackgroundOn()
        renderer.SetBackground(*bottom)
        renderer.SetBackground2(*top)
        self._plotter.render()

    # ── Rendering ──────────────────────────────────────────────────────────────

    def _full_refresh(self) -> None:
        if self._plotter is None:
            return
        self._plotter.clear()
        renderer = self._plotter.renderer
        renderer.RemoveAllLights()
        renderer.SetAutomaticLightCreation(False)
        try:
            renderer.SetUseImageBasedLighting(False)
        except Exception:
            pass

        if self._active_preset == "publication":
            renderer.GradientBackgroundOff()
            renderer.SetBackground(1.0, 1.0, 1.0)
        else:
            bottom, top = _BG_PRESETS.get(self._bg_preset, _BG_PRESETS["Studio"])
            renderer.GradientBackgroundOn()
            renderer.SetBackground(*bottom)
            renderer.SetBackground2(*top)

        self._vedo_mesh = vedo.Mesh([self._vertices, self._faces], c=self._color, alpha=1.0)
        if self._gradient_enabled or self._field_enabled:
            self._apply_scalar_overlay()
        self._apply_smooth_shading()
        self._apply_material()

        if getattr(self, "_cb_edges", None) and self._cb_edges.isChecked():
            self._apply_edge_visibility(True)

        self._plotter.add(self._vedo_mesh)

        self._axes_actor = None
        if getattr(self, "_cb_axes", None) and self._cb_axes.isChecked():
            self._axes_actor = self._make_numbered_axes(self._vedo_mesh, getattr(self._cb_planes, "isChecked", lambda: False)())
            self._plotter.add(self._axes_actor)

        self._add_lights()
        self._setup_render_passes()

        self._plotter.show(resetcam=True)
        QTimer.singleShot(0, lambda: self._set_view(self._current_view))

    def _apply_scalar_overlay(self) -> bool:
        if self._vedo_mesh is None:
            return False
        values = self._scalar_values_for_vertices()
        if values is None:
            return False
        scalar_values, vmin, vmax = values
        try:
            self._vedo_mesh.pointdata["DensityGradient"] = scalar_values
            self._vedo_mesh.cmap(
                self._active_scalar_cmap(),
                input_array="DensityGradient",
                on="points",
                vmin=vmin,
                vmax=vmax,
            )
            if int(len(self._faces)) <= 160_000:
                self._vedo_mesh.add_scalarbar(
                    title=str(self._visualization_label or "Field"),
                    nlabels=6,
                    label_format=":6.4g",
                )
            return True
        except Exception:
            return False

    def _setup_render_passes(self) -> None:
        """Enable SSAO (ambient occlusion) and FXAA anti-aliasing if available."""
        if not (getattr(self, "_cb_ao", None) and self._cb_ao.isChecked()):
            self._apply_fxaa_only()
            return
        try:
            import vtk as _vtk
            basic = _vtk.vtkRenderStepsPass()

            ssao = _vtk.vtkSSAOPass()
            ssao.SetRadius(0.12)
            ssao.SetBias(0.001)
            ssao.SetKernelSize(128)
            ssao.BlurOn()
            ssao.SetDelegatePass(basic)

            self._plotter.renderer.SetPass(ssao)
            self._ssao_enabled = True
        except Exception:
            self._ssao_enabled = False
            self._apply_fxaa_only()

    def _apply_fxaa_only(self) -> None:
        try:
            self._plotter.renderer.SetPass(None)
        except Exception:
            pass
        try:
            self._plotter.renderer.UseFXAAOn()
        except Exception:
            pass

    # ── Lighting ───────────────────────────────────────────────────────────────

    def _key_pos(self) -> tuple[float, float, float]:
        azimuth   = np.radians(self._sl_key_az.value())
        elevation = np.radians(self._sl_key_el.value())
        d = 9.0
        return (
            d * np.cos(elevation) * np.cos(azimuth),
            d * np.cos(elevation) * np.sin(azimuth),
            d * np.sin(elevation),
        )

    def _shadow_amount(self) -> float:
        slider = getattr(self, "_sl_shadow", None)
        if slider is None:
            return 0.30
        value = max(0.0, min(slider.value() / 100.0, 1.0))
        return value ** 0.58

    @staticmethod
    def _boosted_slider(slider, scale: float = 100.0, exponent: float = 1.0) -> float:
        value = max(float(slider.value()) / scale, 0.0)
        return value ** exponent

    def _soft_lighting_enabled(self) -> bool:
        return self._active_preset in {"clean", "inspect"}

    def _add_publication_lights(self) -> None:
        """Two-light directional rig for clean academic renders (no colored tints)."""
        import vtk as _vtk
        az = np.radians(self._sl_key_az.value())
        el = np.radians(self._sl_key_el.value())
        kx = np.cos(el) * np.cos(az)
        ky = np.cos(el) * np.sin(az)
        kz = np.sin(el)
        d = 12.0
        for pos, intensity in [
            ((kx * d, ky * d, kz * d), self._boosted_slider(self._sl_key_int, 100.0, 1.25)),
            ((-kx * d, -ky * d, kz * d * 0.4), self._boosted_slider(self._sl_fill_int, 140.0, 1.20)),
        ]:
            light = _vtk.vtkLight()
            light.SetPosition(*pos)
            light.SetFocalPoint(0, 0, 0)
            light.SetColor(1.0, 1.0, 1.0)
            light.SetIntensity(intensity)
            light.SetPositional(False)
            self._plotter.renderer.AddLight(light)

    def _add_lights(self) -> None:
        import vtk as _vtk

        if self._active_preset == "publication":
            self._add_publication_lights()
            return

        soft   = self._soft_lighting_enabled()
        shadow = self._shadow_amount()
        kpos   = self._key_pos()

        # Positions relative to key light
        fill_pos = (-kpos[0] * 0.70, -kpos[1] * 0.55,  kpos[2] * 0.30)
        rim_pos  = ( kpos[1] * 0.50, -kpos[0] * 0.50,  abs(kpos[2]) * 0.90)
        top_pos  = ( 0.0,             0.0,              abs(kpos[2]) * 1.60)
        bounce   = (-kpos[0] * 0.40, -kpos[1] * 0.40, -abs(kpos[2]) * 0.60)

        # Scale intensities by contrast/shadow control
        key_s  = 0.08 + 2.15 * (shadow ** 1.35)
        fill_s = 0.05 + 2.20 * ((1.0 - shadow) ** 1.15)
        rim_s  = 0.10 + 1.80 * shadow

        if soft:
            key_s  *= 0.58
            fill_s *= 1.28
            rim_s  *= 0.68

        ki  = self._boosted_slider(self._sl_key_int, 100.0, 1.25) * key_s
        fi  = self._boosted_slider(self._sl_fill_int, 100.0, 1.18) * fill_s
        ri  = self._boosted_slider(self._sl_rim_int, 100.0, 1.25) * rim_s
        top_i   = max(0.0, 0.95 - 0.85 * shadow)
        bounce_i = max(0.0, 0.35 - 0.32 * shadow)

        lights = [
            # position,    intensity,   color (RGB 0-1)
            (kpos,      ki,       (1.00, 0.98, 0.95)),  # warm key
            (fill_pos,  fi,       (0.96, 0.97, 1.00)),  # cool fill
            (rim_pos,   ri,       (0.88, 0.93, 1.00)),  # blue rim
            (top_pos,   top_i,    (1.00, 0.99, 0.96)),  # top fill
            (bounce,    bounce_i, (1.00, 0.97, 0.90)),  # warm bounce
        ]

        # Wide ambient dome for soft presets
        if soft:
            dome_i = max(0.03, 0.95 - 0.82 * shadow)
            for dp in [(9,0,0),(-9,0,0),(0,9,0),(0,-9,0),(0,0,9),(0,0,-5)]:
                lights.append((dp, dome_i, (1.0, 1.0, 1.0)))

        for position, intensity, color in lights:
            light = _vtk.vtkLight()
            light.SetPosition(*position)
            light.SetFocalPoint(0, 0, 0)
            light.SetColor(*color)
            light.SetIntensity(intensity)
            light.SetPositional(True)
            light.SetConeAngle(120.0)
            self._plotter.renderer.AddLight(light)

    # ── Material ───────────────────────────────────────────────────────────────

    def _apply_material(self) -> None:
        if self._vedo_mesh is None:
            return
        prop = self._vedo_mesh.actor.GetProperty()
        prop.LightingOn()
        shadow = self._shadow_amount()
        ambient  = self._boosted_slider(self._sl_ambient, 100.0, 1.10) * max(0.02, 1.60 - 1.45 * shadow)
        diffuse  = self._boosted_slider(self._sl_diffuse, 100.0, 1.08) * (0.18 + 1.38 * shadow)
        specular = self._boosted_slider(self._sl_specular, 100.0, 1.18) * (0.04 + 1.85 * shadow)
        try:
            prop.SetInterpolationToPhong()
        except Exception:
            pass
        prop.SetAmbient(ambient)
        prop.SetDiffuse(diffuse)
        prop.SetSpecular(specular)
        prop.SetSpecularPower(self._sl_spec_pow.value())
        if not (self._gradient_enabled or self._field_enabled):
            try:
                prop.SetColor(*self._hex_to_rgb(self._color))
                prop.SetOpacity(self._sl_opacity.value() / 100.0)
            except Exception:
                pass

    def _apply_edge_visibility(self, show: bool) -> None:
        if self._vedo_mesh is None:
            return
        prop = self._vedo_mesh.actor.GetProperty()
        prop.SetEdgeVisibility(show)
        if show:
            if self._active_preset == "publication":
                prop.SetEdgeColor(0.05, 0.05, 0.05)
                prop.SetLineWidth(1.2)
            else:
                prop.SetEdgeColor(0.08, 0.08, 0.10)
                prop.SetLineWidth(0.7)
            prop.SetRenderLinesAsTubes(False)

    def _apply_smooth_shading(self) -> None:
        smooth_btn = getattr(self, "_cb_smooth", None)
        if self._vedo_mesh is None or smooth_btn is None or not smooth_btn.isChecked():
            return
        try:
            self._vedo_mesh.compute_normals(points=True, cells=True, feature_angle=120, consistency=True)
        except Exception:
            try:
                self._vedo_mesh.compute_normals(points=True, cells=True)
            except Exception:
                pass

    # ── Slots ──────────────────────────────────────────────────────────────────

    def _on_material(self, _=None) -> None:
        if self._vedo_mesh is None:
            return
        self._apply_material()
        self._plotter.render()

    def _on_shadow(self, _=None) -> None:
        if self._vedo_mesh is None:
            return
        self._apply_material()
        self._plotter.renderer.RemoveAllLights()
        self._add_lights()
        self._plotter.render()

    def _on_lights(self, _=None) -> None:
        self._plotter.renderer.RemoveAllLights()
        self._add_lights()
        self._plotter.render()

    def _on_opacity(self, _=None) -> None:
        if self._vedo_mesh is None:
            return
        try:
            self._vedo_mesh.actor.GetProperty().SetOpacity(self._sl_opacity.value() / 100.0)
        except Exception:
            return
        self._plotter.render()

    def _pick_mesh_color(self) -> None:
        selected = QColorDialog.getColor(QColor(self._color), self)
        if not selected.isValid():
            return
        self._color = selected.name()
        self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")
        if self._vedo_mesh is not None and not (self._gradient_enabled or self._field_enabled):
            try:
                self._vedo_mesh.actor.GetProperty().SetColor(*self._hex_to_rgb(self._color))
            except Exception:
                pass
            self._plotter.render()

    def _toggle_axes(self, state: bool) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        if state:
            if self._axes_actor is None:
                self._axes_actor = self._make_numbered_axes(
                    self._vedo_mesh,
                    getattr(self._cb_planes, "isChecked", lambda: False)(),
                )
            self._plotter.add(self._axes_actor)
        elif self._axes_actor is not None:
            self._plotter.remove(self._axes_actor)
        self._plotter.render()

    def _toggle_axis_planes(self, _state: bool) -> None:
        if self._plotter is None or self._vedo_mesh is None or not self._cb_axes.isChecked():
            return
        if self._axes_actor is not None:
            try:
                self._plotter.remove(self._axes_actor)
            except Exception:
                pass
        self._axes_actor = self._make_numbered_axes(self._vedo_mesh, self._cb_planes.isChecked())
        self._plotter.add(self._axes_actor)
        self._plotter.render()

    def _toggle_edges(self, checked: bool) -> None:
        self._apply_edge_visibility(checked)
        self._plotter.render()

    def _toggle_ao(self, checked: bool) -> None:
        if self._plotter is None:
            return
        if checked:
            self._setup_render_passes()
        else:
            self._apply_fxaa_only()
        self._plotter.render()

    def _toggle_smooth_shading(self, _checked: bool) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        self._full_refresh()
        self._set_view(self._current_view)

    def _toggle_projection(self, _checked: bool) -> None:
        self._set_view(self._current_view)

    def _toggle_gradient(self, checked: bool) -> None:
        self._gradient_enabled = bool(checked)
        if checked and self._cb_field.isChecked():
            self._cb_field.blockSignals(True)
            self._cb_field.setChecked(False)
            self._cb_field.blockSignals(False)
            self._field_enabled = False
        self._full_refresh()

    def _toggle_field(self, checked: bool) -> None:
        self._field_enabled = bool(checked)
        if checked and self._cb_gradient.isChecked():
            self._cb_gradient.blockSignals(True)
            self._cb_gradient.setChecked(False)
            self._cb_gradient.blockSignals(False)
            self._gradient_enabled = False
        self._full_refresh()

    # ── Camera ──────────────────────────────────────────────────────────────────

    def _set_view(self, view: str) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        self._current_view = view
        bounds = self._vedo_mesh.bounds()
        cx = (bounds[0] + bounds[1]) / 2
        cy = (bounds[2] + bounds[3]) / 2
        cz = (bounds[4] + bounds[5]) / 2
        dist = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4], 1.0) * 2.8
        cam = self._plotter.renderer.GetActiveCamera()
        cam.SetFocalPoint(cx, cy, cz)

        if view == "front":
            cam.SetPosition(cx, cy - dist, cz)
            cam.SetViewUp(0, 0, 1)
        elif view == "top":
            cam.SetPosition(cx, cy, cz + dist)
            cam.SetViewUp(0, 1, 0)
        elif view == "right":
            cam.SetPosition(cx + dist, cy, cz)
            cam.SetViewUp(0, 0, 1)
        else:  # iso — natural 3/4 view angle
            az = np.radians(-38)
            el = np.radians(26)
            cam.SetPosition(
                cx + dist * np.cos(el) * np.cos(az),
                cy + dist * np.cos(el) * np.sin(az),
                cz + dist * np.sin(el),
            )
            cam.SetViewUp(0, 0, 1)

        ortho = self._orthographic_active_for_view(view)
        if ortho:
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._parallel_scale_for_view(bounds, view))
        else:
            cam.ParallelProjectionOff()

        self._plotter.renderer.ResetCamera()
        if ortho:
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._parallel_scale_for_view(bounds, view))
        try:
            if not ortho:
                cam.Zoom(0.90)
        except Exception:
            pass
        self._plotter.render()

    def _orthographic_active_for_view(self, view: str) -> bool:
        if self._active_preset == "publication":
            return True  # all views orthographic in publication mode
        return getattr(self._cb_ortho, "isChecked", lambda: False)() and view in {"front", "top", "right"}

    @staticmethod
    def _parallel_scale_for_view(bounds, view: str) -> float:
        sx = max(bounds[1] - bounds[0], 1e-6)
        sy = max(bounds[3] - bounds[2], 1e-6)
        sz = max(bounds[5] - bounds[4], 1e-6)
        if view == "front":
            return max(sx, sz) * 0.62
        if view == "right":
            return max(sy, sz) * 0.62
        if view == "top":
            return max(sx, sy) * 0.62
        return max(sx, sy, sz) * 0.78

    # ── Reset ──────────────────────────────────────────────────────────────────

    def _reset_defaults(self) -> None:
        self._bg_preset = "Studio"
        for name, btn in self._bg_buttons.items():
            btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
        self._cb_axes.setChecked(True)
        self._cb_planes.setChecked(False)
        self._cb_smooth.setChecked(True)
        self._cb_ortho.setChecked(True)
        self._cb_edges.setChecked(False)
        self._cb_ao.setChecked(False)
        self._apply_preset("studio", render=False)
        self._full_refresh()
        self._set_view(self._current_view)

    # ── Axes ───────────────────────────────────────────────────────────────────

    @staticmethod
    def _make_numbered_axes(mesh, show_planes: bool = False):
        return vedo.Axes(
            mesh,
            xtitle="X", ytitle="Y", ztitle="Z",
            c="#20242A",
            number_of_divisions=5,
            digits=3,
            text_scale=1.35,
            axes_linewidth=2,
            grid_linewidth=1,
            xygrid=show_planes, yzgrid=show_planes, zxgrid=show_planes,
            xygrid2=False, yzgrid2=False, zxgrid2=False,
            xyplane_color="#F7F7F7",
            yzplane_color="#FAFAFA",
            zxplane_color="#FAFAFA",
            xygrid_color="#C8CCD2",
            yzgrid_color="#D5D8DE",
            zxgrid_color="#D5D8DE",
            xyalpha=0.10 if show_planes else 0.0,
            yzalpha=0.06 if show_planes else 0.0,
            zxalpha=0.06 if show_planes else 0.0,
            show_ticks=True,
            xminor_ticks=1, yminor_ticks=1, zminor_ticks=1,
            xtick_length=0.018, ytick_length=0.018, ztick_length=0.018,
            xlabel_size=0.022, ylabel_size=0.022, zlabel_size=0.022,
            xtitle_size=0.032, ytitle_size=0.032, ztitle_size=0.032,
            xlabel_color="#20242A", ylabel_color="#20242A", zlabel_color="#20242A",
            xtitle_color="#111827", ytitle_color="#111827", ztitle_color="#111827",
            xline_color="#BD2D2D", yline_color="#2D7A3E", zline_color="#285A9B",
            z_use_bounds=True,
            use_global=False,
        )

    # ── Utilities ──────────────────────────────────────────────────────────────

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
        value = hex_color.lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]

    def _save_figure(self) -> None:
        """Export the current viewport as a high-resolution PNG (3× render scale)."""
        if self._plotter is None:
            return
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Figure", "lattice_figure.png", "PNG Image (*.png)"
        )
        if not path:
            return
        try:
            import vtk as _vtk
            self._plotter.render()
            filt = _vtk.vtkWindowToImageFilter()
            filt.SetInput(self._plotter.window)
            filt.SetScale(3)
            filt.SetInputBufferTypeToRGB()
            filt.ReadFrontBufferOff()
            filt.Update()
            writer = _vtk.vtkPNGWriter()
            writer.SetFileName(path)
            writer.SetInputConnection(filt.GetOutputPort())
            writer.Write()
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def closeEvent(self, event) -> None:
        try:
            if self._plotter is not None:
                self._plotter.close()
        except Exception:
            pass
        super().closeEvent(event)
