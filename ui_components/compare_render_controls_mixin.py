import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
)

# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# vedo and QVTKRenderWindowInteractor are heavy (pulls in full VTK stack).
# They are loaded on demand the first time a compare window is instantiated so
# that merely importing this module does not inflate cold-start time.
_vedo = None
_QVTKRenderWindowInteractor = None


def _ensure_rendering_libs() -> None:
    """Import vedo and VTK interactor once; subsequent calls are no-ops."""
    global _vedo, _QVTKRenderWindowInteractor
    if _vedo is None:
        import vedo as _v  # noqa: PLC0415
        _vedo = _v
    if _QVTKRenderWindowInteractor is None:
        from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor as _cls  # noqa: PLC0415
        _QVTKRenderWindowInteractor = _cls


# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}

class CompareRenderControlsMixin:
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
                    values = self._trilinear_sample_field(values_array, vertices, grid_min, grid_max, grid_shape)
                    finite_source = values_array[np.isfinite(values_array)]
                else:
                    return None
                values = np.nan_to_num(values.astype(np.float32, copy=False), nan=0.0, posinf=0.0, neginf=0.0)
                vmin = float(np.min(finite_source)) if finite_source.size else float(np.min(values))
                vmax = float(np.max(finite_source)) if finite_source.size else float(np.max(values))
            else:
                return None
            if abs(vmax - vmin) <= 1e-9:
                eps = max(abs(vmax) * 1e-6, 1e-6)
                vmin -= eps
                vmax += eps
            return values, vmin, vmax

        @staticmethod
        def _trilinear_sample_field(
            field: np.ndarray,
            vertices: np.ndarray,
            grid_min: np.ndarray,
            grid_max: np.ndarray,
            grid_shape: np.ndarray,
        ) -> np.ndarray:
            values = np.asarray(field, dtype=np.float32)
            span = np.maximum(grid_max - grid_min, 1e-6)
            coords = np.clip((vertices - grid_min) / span, 0.0, 1.0) * np.maximum(grid_shape - 1, 1)
            lower = np.floor(coords).astype(np.int32)
            upper = np.minimum(lower + 1, np.maximum(grid_shape - 1, 0))
            lower = np.maximum(lower, 0)
            weights = (coords - lower).astype(np.float32, copy=False)
            x0, y0, z0 = lower[:, 0], lower[:, 1], lower[:, 2]
            x1, y1, z1 = upper[:, 0], upper[:, 1], upper[:, 2]
            wx, wy, wz = weights[:, 0], weights[:, 1], weights[:, 2]
            c000 = values[x0, y0, z0]
            c100 = values[x1, y0, z0]
            c010 = values[x0, y1, z0]
            c110 = values[x1, y1, z0]
            c001 = values[x0, y0, z1]
            c101 = values[x1, y0, z1]
            c011 = values[x0, y1, z1]
            c111 = values[x1, y1, z1]
            c00 = c000 * (1.0 - wx) + c100 * wx
            c10 = c010 * (1.0 - wx) + c110 * wx
            c01 = c001 * (1.0 - wx) + c101 * wx
            c11 = c011 * (1.0 - wx) + c111 * wx
            c0 = c00 * (1.0 - wy) + c10 * wy
            c1 = c01 * (1.0 - wy) + c11 * wy
            return (c0 * (1.0 - wz) + c1 * wz).astype(np.float32, copy=False)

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

            self._vedo_mesh = _vedo.Mesh([self._vertices, self._faces], c=self._color, alpha=1.0)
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
