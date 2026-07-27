import numpy as np
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
)

from .camera_view_orientation import camera_direction


# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}

class CompareRenderControlsMixin:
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

            if not render or self._plotter is None or self._vedo_mesh is None:
                return

            if name == "publication":
                renderer = self._plotter.renderer
                renderer.GradientBackgroundOff()
                renderer.SetBackground(1.0, 1.0, 1.0)
            else:
                bottom, top = _BG_PRESETS.get(self._bg_preset, _BG_PRESETS["Studio"])
                self._plotter.renderer.GradientBackgroundOn()
                self._plotter.renderer.SetBackground(*bottom)
                self._plotter.renderer.SetBackground2(*top)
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

        def _full_refresh(self) -> None:
            raise NotImplementedError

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
                prop.SetInterpolationToFlat()
            except Exception:
                pass
            prop.SetAmbient(ambient)
            prop.SetDiffuse(diffuse)
            prop.SetSpecular(specular)
            prop.SetSpecularPower(self._sl_spec_pow.value())
            if not (self._gradient_enabled or self._field_enabled):
                try:
                    prop.SetColor(*self._hex_to_rgb(self._color))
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
            else:  # iso â€” natural 3/4 view angle
                direction = camera_direction(view)
                cam.SetPosition(*(center + dist * value for center, value in zip((cx, cy, cz), direction)))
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
