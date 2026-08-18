import numpy as np
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
)

from .camera_view_orientation import camera_direction


# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class CompareRenderControlsMixin:
        def _apply_bg_preset(self, name: str) -> None:
            self._bg_preset = name
            self._custom_background_colors = None
            for preset_name, btn in self._bg_buttons.items():
                btn.setStyleSheet(self._bg_btn_style(preset_name == name))
            self._save_active_render_preset()
            if self._plotter is None:
                return
            bottom, top = self._current_background_colors()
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

        def _add_lights(self) -> None:
            import vtk as _vtk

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
            if not self._scalar_overlay_enabled():
                try:
                    prop.SetColor(*self._hex_to_rgb(self._color))
                except Exception:
                    pass

        def _scalar_overlay_enabled(self) -> bool:
            owner = getattr(self, "_owner", None)
            if owner is None:
                return False
            gradient = bool(getattr(owner, "gradient_enabled", False))
            field = bool(getattr(owner, "field_view_enabled", False))
            return gradient or field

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
            if self._plotter is None:
                return
            self._plotter.renderer.RemoveAllLights()
            self._add_lights()
            self._plotter.render()

        def _pick_mesh_color(self) -> None:
            selected = QColorDialog.getColor(QColor(self._color), self)
            if not selected.isValid():
                return
            self._color = selected.name()
            self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")
            if self._vedo_mesh is not None and not self._scalar_overlay_enabled():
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

        def _toggle_projection(self, _checked: bool) -> None:
            self._set_view(self._current_view)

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
