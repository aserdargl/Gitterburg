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


class _VedoCompareWindow(QWidget):
    """Standalone Vedo preview with adjustable backdrop lighting."""

    def __init__(self, title, vertices, faces, base_color, tone, roughness, metallic, light_azimuth, light_elevation):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(title)
        self.resize(1080, 720)

        self._vertices = vertices
        self._faces = faces
        self._color = _compute_display_color(base_color, tone)
        self._bg_color = "#FFFFFF"
        self._vtk_widget = None
        self._plotter = None
        self._vedo_mesh = None
        self._axes_actor = None
        self._use_pbr = False
        self._current_view = "iso"
        self._active_preset = "studio"
        self._preset_buttons = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.setStyleSheet("QSplitter::handle { background: #C8C0A0; }")
        root.addWidget(splitter)

        self._vtk_widget = QVTKRenderWindowInteractor(self)
        self._plotter = vedo.Plotter(qt_widget=self._vtk_widget, bg=self._bg_color, interactive=False)
        splitter.addWidget(self._vtk_widget)
        splitter.addWidget(self._build_ctrl_panel(roughness, metallic, light_azimuth, light_elevation))
        splitter.setSizes([840, 240])

        self._full_refresh()

    def _build_ctrl_panel(self, roughness, metallic, light_azimuth, light_elevation) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(240)
        panel.setStyleSheet("background: #F7F3E6;")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(8)

        heading = QLabel("Vedo Controls")
        heading.setStyleSheet("font-size: 13px; font-weight: 700; color: #1E3018;")
        lay.addWidget(heading)

        color_box = QGroupBox("Color")
        color_box.setStyleSheet(self._group_style())
        color_grid = QGridLayout(color_box)
        color_grid.setContentsMargins(8, 10, 8, 8)
        color_grid.setHorizontalSpacing(6)
        color_grid.setVerticalSpacing(5)

        self._btn_mesh_color = QPushButton()
        self._btn_mesh_color.setFixedSize(44, 20)
        self._btn_mesh_color.clicked.connect(self._pick_mesh_color)
        self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")

        self._btn_bg_color = QPushButton()
        self._btn_bg_color.setFixedSize(44, 20)
        self._btn_bg_color.clicked.connect(self._pick_bg_color)
        self._btn_bg_color.setStyleSheet(f"background:{self._bg_color}; border:1px solid #888; border-radius:4px;")

        color_grid.addWidget(QLabel("Mesh"), 0, 0)
        color_grid.addWidget(self._btn_mesh_color, 0, 1)
        color_grid.addWidget(QLabel("Background"), 1, 0)
        color_grid.addWidget(self._btn_bg_color, 1, 1)
        lay.addWidget(color_box)

        preset_box = QGroupBox("Presets")
        preset_box.setStyleSheet(self._group_style())
        preset_grid = QGridLayout(preset_box)
        preset_grid.setContentsMargins(8, 10, 8, 8)
        preset_grid.setHorizontalSpacing(2)
        preset_grid.setVerticalSpacing(2)
        for col, (label, preset) in enumerate([("Clean", "clean"), ("Studio", "studio"), ("Inspect", "inspect")]):
            button = self._make_preset_button(label, preset == self._active_preset)
            button.clicked.connect(lambda _, p=preset: self._apply_preset(p))
            self._preset_buttons[preset] = button
            preset_grid.addWidget(button, 0, col)
        lay.addWidget(preset_box)

        mat_box = QGroupBox("Material")
        mat_box.setStyleSheet(self._group_style())
        mat_grid = QGridLayout(mat_box)
        mat_grid.setContentsMargins(8, 10, 8, 8)
        mat_grid.setHorizontalSpacing(6)
        mat_grid.setVerticalSpacing(5)
        self._sl_shadow = self._make_slider(0, 100, 30, self._on_shadow, mat_grid, 0, "Shadow")
        self._sl_ambient = self._make_slider(0, 100, 76, self._on_material, mat_grid, 1, "Ambient")
        self._sl_diffuse = self._make_slider(0, 100, 82, self._on_material, mat_grid, 2, "Diffuse")
        self._sl_specular = self._make_slider(0, 100, 26, self._on_material, mat_grid, 3, "Specular")
        self._sl_spec_pow = self._make_slider(1, 128, 45, self._on_material, mat_grid, 4, "Spec Pow")
        lay.addWidget(mat_box)

        light_box = QGroupBox("Lighting")
        light_box.setStyleSheet(self._group_style())
        light_grid = QGridLayout(light_box)
        light_grid.setContentsMargins(8, 10, 8, 8)
        light_grid.setHorizontalSpacing(6)
        light_grid.setVerticalSpacing(5)
        self._sl_key_int = self._make_slider(0, 240, 135, self._on_lights, light_grid, 0, "Key")
        self._sl_fill_int = self._make_slider(0, 240, 135, self._on_lights, light_grid, 1, "Fill")
        self._sl_rim_int = self._make_slider(0, 240, 65, self._on_lights, light_grid, 2, "Rim")
        self._sl_key_az = self._make_slider(-180, 180, light_azimuth, self._on_lights, light_grid, 3, "Key Az")
        self._sl_key_el = self._make_slider(-90, 90, light_elevation, self._on_lights, light_grid, 4, "Key El")
        lay.addWidget(light_box)

        toggle_box = QGroupBox("Toggles")
        toggle_box.setStyleSheet(self._group_style())
        toggle_grid = QGridLayout(toggle_box)
        toggle_grid.setContentsMargins(8, 10, 8, 8)
        toggle_grid.setHorizontalSpacing(2)
        toggle_grid.setVerticalSpacing(2)

        self._cb_axes = self._make_toggle_button("Show Axes", True)
        self._cb_axes.setChecked(True)
        self._cb_axes.toggled.connect(self._toggle_axes)
        self._cb_planes = self._make_toggle_button("Planes", False)
        self._cb_planes.setChecked(False)
        self._cb_planes.toggled.connect(self._toggle_axis_planes)
        self._cb_smooth = self._make_toggle_button("Smooth", True)
        self._cb_smooth.setChecked(True)
        self._cb_smooth.toggled.connect(self._toggle_smooth_shading)
        self._cb_ortho = self._make_toggle_button("Ortho", True)
        self._cb_ortho.setChecked(True)
        self._cb_ortho.toggled.connect(self._toggle_projection)

        for index, button in enumerate([
            self._cb_axes,
            self._cb_planes,
            self._cb_smooth,
            self._cb_ortho,
        ]):
            toggle_grid.addWidget(button, index // 3, index % 3)
        lay.addWidget(toggle_box)

        view_box = QGroupBox("View")
        view_box.setStyleSheet(self._group_style())
        view_grid = QGridLayout(view_box)
        view_grid.setContentsMargins(8, 10, 8, 8)
        view_grid.setHorizontalSpacing(5)
        view_grid.setVerticalSpacing(5)
        button_style = (
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:6px; border:1px solid #B4C2D6; padding:0px; font-size:11px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:pressed { background:#D4DCF0; }"
        )
        for col, (label, view) in enumerate([("Front", "front"), ("Top", "top"), ("Right", "right"), ("Iso", "iso")]):
            button = QPushButton(label)
            button.setFixedHeight(25)
            button.setStyleSheet(button_style)
            button.clicked.connect(lambda _, v=view: self._set_view(v))
            view_grid.addWidget(button, 0, col)
        lay.addWidget(view_box)

        reset_button = QPushButton("Reset Defaults")
        reset_button.setFixedHeight(30)
        reset_button.setStyleSheet(
            "QPushButton { background:#3B5323; color:#EAE0C0; font-weight:700; "
            "border-radius:6px; border:1px solid #2A3C18; padding:0px; }"
            "QPushButton:hover { background:#4A6329; }"
            "QPushButton:pressed { background:#2A3C18; padding:0px; }"
        )
        reset_button.clicked.connect(self._reset_defaults)
        lay.addWidget(reset_button)
        lay.addStretch(1)
        return panel

    @staticmethod
    def _group_style() -> str:
        return (
            "QGroupBox { font-weight:700; font-size:11px; color:#2A3C18; "
            "border:1px solid #C8B87A; border-radius:5px; margin-top:6px; background:#FDFAF0; }"
            "QGroupBox::title { subcontrol-origin:margin; left:8px; padding:0 3px; }"
        )

    @staticmethod
    def _make_slider(lo, hi, val, callback, grid, row, label):
        label_widget = QLabel(label)
        label_widget.setStyleSheet("font-size:10px; color:#2A3C18;")
        slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        slider.setFixedHeight(16)
        slider.valueChanged.connect(callback)
        grid.addWidget(label_widget, row, 0)
        grid.addWidget(slider, row, 1)
        return slider

    @staticmethod
    def _make_toggle_button(text: str, checked: bool) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setChecked(checked)
        button.setFixedSize(60, 25)
        button.setStyleSheet(
            "QPushButton { background:#A83A2E; color:white; font-weight:700; "
            "border-radius:5px; border:1px solid #76251D; padding:0px; font-size:11px; }"
            "QPushButton:hover { border:1px solid #5F1D17; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return button

    @staticmethod
    def _make_preset_button(text: str, checked: bool) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setChecked(checked)
        button.setFixedSize(65, 25)
        button.setStyleSheet(
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:11px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return button

    @staticmethod
    def _preset_values(name: str) -> dict:
        presets = {
            "clean": {
                "shadow": 0,
                "ambient": 94,
                "diffuse": 54,
                "specular": 8,
                "spec_pow": 20,
                "key": 70,
                "fill": 190,
                "rim": 25,
                "key_az": -35,
                "key_el": 45,
            },
            "studio": {
                "shadow": 30,
                "ambient": 76,
                "diffuse": 82,
                "specular": 26,
                "spec_pow": 45,
                "key": 135,
                "fill": 135,
                "rim": 65,
                "key_az": -40,
                "key_el": 50,
            },
            "inspect": {
                "shadow": 5,
                "ambient": 92,
                "diffuse": 58,
                "specular": 10,
                "spec_pow": 25,
                "key": 85,
                "fill": 205,
                "rim": 35,
                "key_az": -35,
                "key_el": 50,
            },
        }
        return presets.get(name, presets["studio"])

    def _apply_preset(self, name: str, render: bool = True) -> None:
        self._active_preset = name if name in {"clean", "studio", "inspect"} else "studio"
        for preset, button in getattr(self, "_preset_buttons", {}).items():
            button.blockSignals(True)
            button.setChecked(preset == self._active_preset)
            button.blockSignals(False)

        values = self._preset_values(self._active_preset)
        slider_values = [
            (self._sl_shadow, values["shadow"]),
            (self._sl_ambient, values["ambient"]),
            (self._sl_diffuse, values["diffuse"]),
            (self._sl_specular, values["specular"]),
            (self._sl_spec_pow, values["spec_pow"]),
            (self._sl_key_int, values["key"]),
            (self._sl_fill_int, values["fill"]),
            (self._sl_rim_int, values["rim"]),
            (self._sl_key_az, values["key_az"]),
            (self._sl_key_el, values["key_el"]),
        ]
        for slider, value in slider_values:
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)

        if not render or self._plotter is None or self._vedo_mesh is None:
            return
        self._apply_material()
        self._plotter.renderer.RemoveAllLights()
        self._add_lights()
        self._plotter.render()

    def _hex_to_rgb(self, hex_color: str):
        value = hex_color.lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def _key_pos(self):
        import numpy as np

        azimuth = np.radians(self._sl_key_az.value())
        elevation = np.radians(self._sl_key_el.value())
        distance = 8.0
        return (
            distance * np.cos(elevation) * np.cos(azimuth),
            distance * np.cos(elevation) * np.sin(azimuth),
            distance * np.sin(elevation),
        )

    def _add_lights(self) -> None:
        import vtk as _vtk

        soft_mode = self._soft_lighting_enabled()
        shadow = self._shadow_amount()
        key_pos = self._key_pos()
        fill_pos = (-key_pos[0] * 0.65, -key_pos[1] * 0.55, key_pos[2] * 0.35)
        rim_pos = (key_pos[1] * 0.45, -key_pos[0] * 0.55, abs(key_pos[2]) * 0.75)
        head_pos = (0.0, -8.0, 6.0)
        key_scale = 0.45 + 0.55 * shadow
        fill_scale = 1.30 - 0.28 * shadow
        rim_scale = 0.75 + 0.25 * shadow
        head_intensity = 0.82 - 0.22 * shadow
        if soft_mode:
            key_scale *= 0.62
            fill_scale *= 1.22
            rim_scale *= 0.72
            head_intensity += 0.14
        lights = [
            (key_pos, (self._sl_key_int.value() / 100.0) * key_scale, (1.0, 1.0, 1.0)),
            (fill_pos, (self._sl_fill_int.value() / 100.0) * fill_scale, (1.0, 0.98, 0.92)),
            (rim_pos, (self._sl_rim_int.value() / 100.0) * rim_scale, (0.88, 0.94, 1.0)),
            (head_pos, head_intensity, (1.0, 1.0, 1.0)),
        ]
        soft_intensity = (0.52 if soft_mode else max(0.0, 1.0 - shadow) * 0.24)
        if soft_intensity > 0.01:
            for soft_pos in [(8, 0, 0), (-8, 0, 0), (0, 8, 0), (0, -8, 0), (0, 0, 8), (0, 0, -8)]:
                lights.append((soft_pos, soft_intensity, (1.0, 1.0, 1.0)))
        for position, intensity, color in lights:
            light = _vtk.vtkLight()
            light.SetPosition(*position)
            light.SetFocalPoint(0, 0, 0)
            light.SetColor(*color)
            light.SetIntensity(intensity)
            light.SetPositional(True)
            light.SetConeAngle(110.0)
            self._plotter.renderer.AddLight(light)

    def _shadow_amount(self) -> float:
        slider = getattr(self, "_sl_shadow", None)
        return (slider.value() / 100.0) if slider is not None else 0.25

    def _apply_material(self) -> None:
        if self._vedo_mesh is None:
            return
        prop = self._vedo_mesh.actor.GetProperty()
        prop.LightingOn()
        shadow = self._shadow_amount()
        ambient = max(self._sl_ambient.value() / 100.0, 0.88 - 0.28 * shadow)
        diffuse = (self._sl_diffuse.value() / 100.0) * (0.72 + 0.28 * shadow)
        specular = (self._sl_specular.value() / 100.0) * (0.45 + 0.55 * shadow)
        try:
            prop.SetInterpolationToPhong()
        except Exception:
            self._use_pbr = False
            try:
                prop.SetInterpolationToPhong()
            except Exception:
                pass
        prop.SetAmbient(ambient)
        prop.SetDiffuse(diffuse)
        prop.SetSpecular(specular)
        prop.SetSpecularPower(self._sl_spec_pow.value())
        try:
            prop.SetColor(*self._hex_to_rgb(self._color))
        except Exception:
            pass

    def _full_refresh(self) -> None:
        if self._plotter is None:
            return
        self._plotter.clear()
        renderer = self._plotter.renderer
        renderer.RemoveAllLights()
        renderer.SetBackground(*self._hex_to_rgb(self._bg_color))
        try:
            renderer.SetUseImageBasedLighting(False)
            renderer.SetAutomaticLightCreation(False)
        except Exception:
            pass

        self._vedo_mesh = vedo.Mesh([self._vertices, self._faces], c=self._color, alpha=1.0)
        self._apply_smooth_shading()
        self._apply_material()
        self._plotter.add(self._vedo_mesh)

        self._axes_actor = None
        if self._cb_axes.isChecked():
            self._axes_actor = self._make_numbered_axes(self._vedo_mesh, self._cb_planes.isChecked())
            self._plotter.add(self._axes_actor)

        self._add_lights()
        self._plotter.show(resetcam=True)
        QTimer.singleShot(0, self._plotter.render)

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

    def _pick_mesh_color(self) -> None:
        selected = QColorDialog.getColor(QColor(self._color), self)
        if not selected.isValid():
            return
        self._color = selected.name()
        self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")
        self._full_refresh()

    def _pick_bg_color(self) -> None:
        selected = QColorDialog.getColor(QColor(self._bg_color), self)
        if not selected.isValid():
            return
        self._bg_color = selected.name()
        self._btn_bg_color.setStyleSheet(f"background:{self._bg_color}; border:1px solid #888; border-radius:4px;")
        self._plotter.renderer.SetBackground(*self._hex_to_rgb(self._bg_color))
        self._plotter.renderer.RemoveAllLights()
        self._add_lights()
        self._plotter.render()

    def _soft_lighting_enabled(self) -> bool:
        return self._active_preset in {"clean", "inspect"}

    def _toggle_axes(self, state: bool) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        if state:
            if self._axes_actor is None:
                self._axes_actor = self._make_numbered_axes(self._vedo_mesh, self._cb_planes.isChecked())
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

    def _apply_smooth_shading(self) -> None:
        smooth_button = getattr(self, "_cb_smooth", None)
        if self._vedo_mesh is None or smooth_button is None or not smooth_button.isChecked():
            return
        try:
            self._vedo_mesh.compute_normals(points=True, cells=True, feature_angle=120, consistency=True)
        except Exception:
            try:
                self._vedo_mesh.compute_normals(points=True, cells=True)
            except Exception:
                pass

    def _toggle_smooth_shading(self, _checked: bool) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        self._full_refresh()
        self._set_view(self._current_view)

    def _set_view(self, view: str) -> None:
        if self._plotter is None or self._vedo_mesh is None:
            return
        self._current_view = view
        bounds = self._vedo_mesh.bounds()
        cx, cy, cz = (bounds[0] + bounds[1]) / 2, (bounds[2] + bounds[3]) / 2, (bounds[4] + bounds[5]) / 2
        distance = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4], 1.0) * 3.0
        cam = self._plotter.renderer.GetActiveCamera()
        cam.SetFocalPoint(cx, cy, cz)
        if view == "front":
            cam.SetPosition(cx, cy - distance, cz)
            cam.SetViewUp(0, 0, 1)
        elif view == "top":
            cam.SetPosition(cx, cy, cz + distance)
            cam.SetViewUp(0, 1, 0)
        elif view == "right":
            cam.SetPosition(cx + distance, cy, cz)
            cam.SetViewUp(0, 0, 1)
        else:
            cam.SetPosition(cx + distance, cy - distance, cz + distance)
            cam.SetViewUp(0, 0, 1)
        if self._orthographic_active_for_view(view):
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._parallel_scale_for_view(bounds, view))
        else:
            cam.ParallelProjectionOff()
        self._plotter.renderer.ResetCamera()
        if self._orthographic_active_for_view(view):
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._parallel_scale_for_view(bounds, view))
        try:
            if not self._orthographic_active_for_view(view):
                cam.Zoom(0.88)
        except Exception:
            pass
        self._plotter.render()

    def _orthographic_active_for_view(self, view: str) -> bool:
        return self._cb_ortho.isChecked() and view in {"front", "top", "right"}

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

    def _toggle_projection(self, _checked: bool) -> None:
        self._set_view(self._current_view)

    def _reset_defaults(self) -> None:
        self._bg_color = "#FFFFFF"
        self._btn_bg_color.setStyleSheet(f"background:{self._bg_color}; border:1px solid #888; border-radius:4px;")
        self._apply_preset("studio", render=False)
        self._cb_axes.setChecked(True)
        self._cb_planes.setChecked(False)
        self._cb_smooth.setChecked(True)
        self._cb_ortho.setChecked(True)
        self._full_refresh()
        self._set_view(self._current_view)

    @staticmethod
    def _make_numbered_axes(mesh, show_planes: bool = False):
        return vedo.Axes(
            mesh,
            xtitle="X",
            ytitle="Y",
            ztitle="Z",
            c="#20242A",
            number_of_divisions=5,
            digits=3,
            text_scale=1.35,
            axes_linewidth=2,
            grid_linewidth=1,
            xygrid=show_planes,
            yzgrid=show_planes,
            zxgrid=show_planes,
            xygrid2=False,
            yzgrid2=False,
            zxgrid2=False,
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
            xminor_ticks=1,
            yminor_ticks=1,
            zminor_ticks=1,
            xtick_length=0.018,
            ytick_length=0.018,
            ztick_length=0.018,
            xlabel_size=0.022,
            ylabel_size=0.022,
            zlabel_size=0.022,
            xtitle_size=0.032,
            ytitle_size=0.032,
            ztitle_size=0.032,
            xlabel_color="#20242A",
            ylabel_color="#20242A",
            zlabel_color="#20242A",
            xtitle_color="#111827",
            ytitle_color="#111827",
            ztitle_color="#111827",
            xline_color="#BD2D2D",
            yline_color="#2D7A3E",
            zline_color="#285A9B",
            z_use_bounds=True,
            use_global=False,
        )

    def closeEvent(self, event):
        try:
            if self._plotter is not None:
                self._plotter.close()
        except Exception:
            pass
        super().closeEvent(event)
