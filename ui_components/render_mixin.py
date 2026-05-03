import colorsys

import numpy as np

from .custom_widgets import (
    _compute_display_color,
    _slider_to_azimuth,
    _slider_to_elevation,
    _azimuth_to_slider,
    _elevation_to_slider,
)
from localization import TEXTS, UI_LABELS

REGION_RENDER_COLORS = [
    "#E53935",
    "#1E88E5",
    "#43A047",
    "#FDD835",
    "#8E24AA",
    "#FB8C00",
    "#00ACC1",
    "#3949AB",
]


class RenderMixin:
    """Rendering, lighting, colour, and camera logic for the ALD application."""

    @staticmethod
    def _unit_vector(values) -> np.ndarray:
        vector = np.asarray(values, dtype=float)
        norm = float(np.linalg.norm(vector))
        if norm <= 1e-9:
            return vector
        return vector / norm

    def _sync_view_button_states(self, view_name: str) -> None:
        if hasattr(self, "view_buttons"):
            for name, button in self.view_buttons.items():
                button.blockSignals(True)
                button.setChecked(name == view_name)
                button.blockSignals(False)
        if hasattr(self, "viewport_view_buttons"):
            for name, button in self.viewport_view_buttons.items():
                button.blockSignals(True)
                button.setChecked(name == view_name)
                button.blockSignals(False)
        axis_active = {
            "Right": "X",
            "Side": "X",
            "X": "X",
            "X'": "X'",
            "Front": "Y",
            "Y": "Y",
            "Y'": "Y'",
            "Top": "Z",
            "Z": "Z",
            "Bottom": "Z'",
            "Z'": "Z'",
        }.get(view_name)
        if hasattr(self, "axis_view_buttons"):
            for name, button in self.axis_view_buttons.items():
                button.blockSignals(True)
                button.setChecked(name == axis_active)
                button.blockSignals(False)

    # ── Camera ────────────────────────────────────────────────────────────

    def _camera_parallel_scale(self, bounds: tuple[float, ...], view_name: str) -> float:
        spans = (
            max(bounds[1] - bounds[0], 1e-6),
            max(bounds[3] - bounds[2], 1e-6),
            max(bounds[5] - bounds[4], 1e-6),
        )
        if view_name in {"Right", "Side", "X", "X'"}:
            return max(spans[1], spans[2]) * 0.62
        if view_name in {"Front", "Y", "Y'"}:
            return max(spans[0], spans[2]) * 0.62
        if view_name == "Iso":
            return max(spans) * 0.78
        return max(spans[0], spans[1]) * 0.62

    def _camera_bounds(self) -> tuple[float, ...]:
        actor = getattr(self, "current_mesh_actor", None)
        if actor is not None:
            try:
                bounds = tuple(float(v) for v in actor.GetBounds())
                if len(bounds) == 6 and all(np.isfinite(bounds)):
                    return bounds
            except Exception:
                pass
        return tuple(float(v) for v in self.current_mesh.bounds)

    def _current_camera_vectors(self) -> tuple[np.ndarray, np.ndarray] | None:
        if self.plotter is None or self.current_mesh is None:
            return None
        cam = self.plotter.renderer.GetActiveCamera()
        b = self._camera_bounds()
        center = np.asarray(
            ((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[4] + b[5]) / 2.0),
            dtype=float,
        )
        position = np.asarray(cam.GetPosition(), dtype=float)
        normal = self._unit_vector(position - center)
        up = self._unit_vector(cam.GetViewUp())
        if np.linalg.norm(normal) <= 1e-9 or np.linalg.norm(up) <= 1e-9:
            return None
        return normal, up

    def _set_custom_camera_default(self, view_name: str) -> None:
        vectors = self._current_camera_vectors()
        if vectors is None:
            return
        normal, up = vectors
        if view_name == "Front":
            front_n, front_up = normal, up
        elif view_name == "Side":
            side_n, side_up = normal, up
            front_up = side_up
            front_n = self._unit_vector(-np.cross(side_up, side_n))
        elif view_name == "Top":
            top_n, top_up = normal, up
            front_n = self._unit_vector(-top_up)
            front_up = top_n
        else:
            return
        if np.linalg.norm(front_n) <= 1e-9 or np.linalg.norm(front_up) <= 1e-9:
            return
        side_n = self._unit_vector(np.cross(front_up, front_n))
        top_n = self._unit_vector(front_up)
        self.custom_camera_views = {
            "Front": (front_n, front_up),
            "Side": (side_n, front_up),
            "Top": (top_n, -front_n),
        }
        self.status.setText(f"{view_name} view default updated.")

    def show_camera_default_menu(self, view_name: str, button, pos) -> None:
        if view_name not in {"Front", "Side", "Top"}:
            return
        from PySide6.QtWidgets import QMenu

        menu = QMenu(button)
        action = menu.addAction(f"Default goruntu yap: {view_name}")
        chosen = menu.exec(button.mapToGlobal(pos))
        if chosen is action:
            self._set_custom_camera_default(view_name)

    def rotate_camera_roll(self, angle: float) -> None:
        if self.plotter is None or self.current_mesh is None:
            return
        cam = self.plotter.renderer.GetActiveCamera()
        cam.Roll(float(angle))
        try:
            self.plotter.renderer.ResetCameraClippingRange()
        except Exception:
            pass
        self.plotter.render()
        self._refresh_embedded_preview()

    @staticmethod
    def _make_numbered_axes(vedo, mesh):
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
            xygrid=True,
            yzgrid=True,
            zxgrid=True,
            xygrid2=False,
            yzgrid2=False,
            zxgrid2=False,
            xyplane_color="#F7F7F7",
            yzplane_color="#FAFAFA",
            zxplane_color="#FAFAFA",
            xygrid_color="#C8CCD2",
            yzgrid_color="#D5D8DE",
            zxgrid_color="#D5D8DE",
            xyalpha=0.10,
            yzalpha=0.06,
            zxalpha=0.06,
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

    def set_camera_view(self, view_name: str) -> None:
        self._sync_view_button_states(view_name)
        if self.plotter is None or self.current_mesh is None:
            return
        b = self._camera_bounds()
        center = ((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[4] + b[5]) / 2.0)
        dist = max(b[1] - b[0], b[3] - b[2], b[5] - b[4], 1.0) * 2.8
        cam = self.plotter.renderer.GetActiveCamera()
        cam.SetWindowCenter(0.0, 0.0)
        cam.SetFocalPoint(*center)
        custom = getattr(self, "custom_camera_views", {}).get(view_name)
        if custom is not None:
            normal, up = custom
            position = np.asarray(center, dtype=float) + self._unit_vector(normal) * dist
            cam.SetPosition(float(position[0]), float(position[1]), float(position[2]))
            cam.SetViewUp(*self._unit_vector(up))
        elif view_name in {"Front", "Y"}:
            cam.SetPosition(center[0], center[1] + dist, center[2])
            cam.SetViewUp(0, 0, 1)
        elif view_name in {"Y'"}:
            cam.SetPosition(center[0], center[1] - dist, center[2])
            cam.SetViewUp(0, 0, 1)
        elif view_name in {"Top", "Z"}:
            cam.SetPosition(center[0], center[1], center[2] + dist)
            cam.SetViewUp(0, -1, 0)
        elif view_name in {"Bottom", "Z'"}:
            cam.SetPosition(center[0], center[1], center[2] - dist)
            cam.SetViewUp(0, 1, 0)
        elif view_name in {"Right", "Side", "X"}:
            cam.SetPosition(center[0] + dist, center[1], center[2])
            cam.SetViewUp(0, 0, 1)
        elif view_name in {"X'"}:
            cam.SetPosition(center[0] - dist, center[1], center[2])
            cam.SetViewUp(0, 0, 1)
        else:
            cam.SetPosition(center[0] + dist, center[1] + dist, center[2] + dist)
            cam.SetViewUp(0, 0, 1)
        is_orthographic_view = view_name in {
            "Front",
            "Right",
            "Side",
            "Top",
            "Bottom",
            "X",
            "X'",
            "Y",
            "Y'",
            "Z",
            "Z'",
        }
        if is_orthographic_view:
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._camera_parallel_scale(b, view_name))
        else:
            cam.ParallelProjectionOff()
        try:
            self.plotter.renderer.ResetCamera(*b)
        except Exception:
            try:
                self.plotter.renderer.ResetCamera()
            except Exception:
                pass
        if is_orthographic_view:
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._camera_parallel_scale(b, view_name))
        try:
            if not is_orthographic_view:
                cam.Zoom(0.88)
        except Exception:
            pass
        try:
            self.plotter.renderer.ResetCameraClippingRange(*b)
        except Exception:
            try:
                self.plotter.renderer.ResetCameraClippingRange()
            except Exception:
                pass
        self.plotter.render()
        self._refresh_embedded_preview()

    # ── Rendering ─────────────────────────────────────────────────────────

    def apply_render_settings(self, reset_camera: bool) -> None:
        if self.current_mesh is None:
            return
        render_color = self._apply_matte_to_hex(_compute_display_color(self.current_color, self.current_tone))
        self.color_preview.setStyleSheet(f"background: {render_color}; border: none;")
        self.preview_hint.hide()

        self.plotter.clear()
        self.plotter.renderer.RemoveAllLights()
        self.plotter.renderer.SetBackground(0.965, 0.972, 0.965)

        display_mesh = self._mesh_for_display()
        if display_mesh is None or display_mesh.n_points == 0:
            self.plotter.render()
            self._refresh_embedded_preview()
            return

        self.current_region_vedo_meshes = []
        self.current_region_mesh_actors = []
        scalar_overlay_enabled = (
            getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False)
        )
        if scalar_overlay_enabled:
            if self._add_scalar_actor_direct(display_mesh):
                self.current_vedo_mesh = None
                self.current_axes_actor = None
                self._apply_fast_section_plane(render=False)
                self._add_merge_region_overlay()
                if reset_camera:
                    self.set_camera_view("Iso")
                else:
                    self.plotter.render()
                    self._refresh_embedded_preview()
                return
            self.gradient_enabled = False
            self.field_view_enabled = False
            for button_name in ("gradient_button", "field_view_button"):
                button = getattr(self, button_name, None)
                if button is not None:
                    button.blockSignals(True)
                    button.setChecked(False)
                    button.blockSignals(False)

        import vedo

        if self._add_region_actor_meshes(display_mesh):
            self.current_vedo_mesh = self.current_region_vedo_meshes[0] if self.current_region_vedo_meshes else None
            self.current_mesh_actor = None
            self.current_axes_actor = None
            self._apply_fast_section_plane(render=False)
            self._add_merge_region_overlay()
            if reset_camera:
                self.set_camera_view("Iso")
            else:
                self.plotter.render()
                self._refresh_embedded_preview()
            return

        self.current_vedo_mesh = vedo.Mesh(display_mesh, c=render_color, alpha=1.0)
        if self._apply_region_cell_colors(self.current_vedo_mesh):
            pass
        elif self._apply_sequential_structure_cell_colors(self.current_vedo_mesh, display_mesh):
            pass
        try:
            self._style_main_mesh_actor(self.current_vedo_mesh.actor)
        except Exception:
            pass
        self.plotter.add(self.current_vedo_mesh)
        self.current_mesh_actor = self.current_vedo_mesh.actor
        self.current_axes_actor = None
        self._apply_fast_section_plane(render=False)
        self._add_merge_region_overlay()

        if reset_camera:
            self.set_camera_view("Iso")
        else:
            self.plotter.render()
            self._refresh_embedded_preview()

    def _style_main_mesh_actor(self, actor) -> None:
        prop = actor.GetProperty()
        prop.SetInterpolationToFlat()
        prop.SetAmbient(0.58)
        prop.SetDiffuse(0.58)
        prop.SetSpecular(0.02)
        prop.SetSpecularPower(6)

    def _add_scalar_actor_direct(self, display_mesh) -> bool:
        if not self._gradient_data_available():
            self.status.setText("No scalar field is available for this model.")
            return False
        try:
            import vtk
            from vtk.util.numpy_support import numpy_to_vtk

            scalar_values, vmin, vmax = self._cached_gradient_values_for_vertices(display_mesh)
            if scalar_values.size == 0 or not np.isfinite(scalar_values).any():
                self.status.setText("Scalar field is empty.")
                return False
            mesh = display_mesh.copy(deep=True)
            use_cell_data = int(getattr(mesh, "n_points", 0) or 0) > 300_000
            if use_cell_data:
                faces = np.asarray(mesh.faces.reshape((-1, 4))[:, 1:4], dtype=np.int64)
                values = scalar_values[faces].mean(axis=1)
            else:
                values = scalar_values
            scalar_array = numpy_to_vtk(np.ascontiguousarray(values, dtype=np.float32), deep=True)
            scalar_array.SetName("ALDScalar")
            if use_cell_data:
                mesh.GetCellData().SetScalars(scalar_array)
                mesh.GetCellData().SetActiveScalars("ALDScalar")
            else:
                mesh.GetPointData().SetScalars(scalar_array)
                mesh.GetPointData().SetActiveScalars("ALDScalar")
            lut = self._vtk_lookup_table(self._active_scalar_cmap(), vmin, vmax)
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(mesh)
            mapper.ScalarVisibilityOn()
            mapper.SetLookupTable(lut)
            mapper.SetScalarRange(float(vmin), float(vmax))
            mapper.SetColorModeToMapScalars()
            if use_cell_data:
                mapper.SetScalarModeToUseCellData()
            else:
                mapper.SetScalarModeToUsePointData()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            self._style_main_mesh_actor(actor)
            self.plotter.renderer.AddActor(actor)
            self.current_mesh_actor = actor
            self.current_scalar_actor = actor
            self.current_scalarbar_actor = self._add_vtk_scalarbar(lut, getattr(self.current_model, "visualization_label", None))
            return True
        except Exception as exc:
            self.status.setText(f"Scalar render failed: {exc}")
            return False

    @staticmethod
    def _vtk_lookup_table(palette_hex: list[str], vmin: float, vmax: float):
        import vtk

        lut = vtk.vtkLookupTable()
        lut.SetNumberOfTableValues(max(len(palette_hex), 2))
        lut.SetRange(float(vmin), float(vmax))
        for index, color in enumerate(palette_hex):
            raw = str(color).strip().lstrip("#")
            try:
                r = int(raw[0:2], 16) / 255.0
                g = int(raw[2:4], 16) / 255.0
                b = int(raw[4:6], 16) / 255.0
            except Exception:
                r, g, b = 1.0, 1.0, 1.0
            lut.SetTableValue(index, r, g, b, 1.0)
        lut.Build()
        return lut

    def _add_vtk_scalarbar(self, lut, title: str | None):
        import vtk

        scalarbar = vtk.vtkScalarBarActor()
        scalarbar.SetLookupTable(lut)
        scalarbar.SetTitle(str(title or ("Field" if getattr(self, "field_view_enabled", False) else "Gradient")))
        scalarbar.SetNumberOfLabels(6)
        scalarbar.SetMaximumWidthInPixels(70)
        scalarbar.SetMaximumHeightInPixels(260)
        scalarbar.SetPosition(0.87, 0.18)
        scalarbar.SetWidth(0.10)
        scalarbar.SetHeight(0.58)
        text_prop = scalarbar.GetLabelTextProperty()
        text_prop.SetColor(0.10, 0.12, 0.16)
        text_prop.SetFontSize(12)
        title_prop = scalarbar.GetTitleTextProperty()
        title_prop.SetColor(0.10, 0.12, 0.16)
        title_prop.SetFontSize(13)
        self.plotter.renderer.AddActor2D(scalarbar)
        return scalarbar

    def _engineering_gradient_cmap(self) -> list[str]:
        return [
            self._apply_matte_to_hex(color)
            for color in ["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"]
        ]

    def _field_view_cmap(self) -> list[str]:
        return [
            self._apply_matte_to_hex(color)
            for color in ["#2446A6", "#1AA3A3", "#4CAF50", "#FDD835", "#EF6C00", "#C62828"]
        ]

    def _active_scalar_cmap(self) -> list[str]:
        if bool(getattr(self, "field_view_enabled", False)):
            return self._field_view_cmap()
        return self._engineering_gradient_cmap()

    @staticmethod
    def _rgba_from_scalar_values(values: np.ndarray, vmin: float, vmax: float, palette_hex: list[str]) -> np.ndarray:
        raw_values = np.asarray(values, dtype=np.float32)
        span = max(float(vmax) - float(vmin), 1e-9)
        normalized = np.clip((raw_values - float(vmin)) / span, 0.0, 1.0)
        palette: list[list[int]] = []
        for color in palette_hex:
            raw = str(color).strip().lstrip("#")
            if len(raw) != 6:
                palette.append([255, 255, 255])
                continue
            try:
                palette.append([int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)])
            except ValueError:
                palette.append([255, 255, 255])
        palette_array = np.asarray(palette, dtype=np.uint8)
        indices = np.clip(
            np.rint(normalized * (len(palette_array) - 1)).astype(np.int32),
            0,
            len(palette_array) - 1,
        )
        colors = np.zeros((len(raw_values), 4), dtype=np.uint8)
        colors[:, :3] = palette_array[indices]
        colors[:, 3] = 255
        return colors

    @staticmethod
    def _force_direct_scalar_mapping(mesh, *, point_data: bool) -> None:
        try:
            actor = mesh.actor
            mapper = actor.GetMapper()
            dataset = mapper.GetInput()
            data = dataset.GetPointData() if point_data else dataset.GetCellData()
            array_name = "PointsRGBA" if point_data else "CellsRGBA"
            scalars = data.GetArray(array_name)
            if scalars is None:
                scalars = data.GetScalars()
            if scalars is not None:
                data.SetActiveScalars(scalars.GetName() or array_name)
            mapper.ScalarVisibilityOn()
            mapper.SetColorModeToDirectScalars()
            if point_data:
                mapper.SetScalarModeToUsePointData()
            else:
                mapper.SetScalarModeToUseCellData()
            dataset.Modified()
            mapper.Modified()
            actor.Modified()
        except Exception:
            pass

    @staticmethod
    def _set_direct_rgba_colors(mesh, colors: np.ndarray, *, point_data: bool) -> None:
        import vtk
        from vtk.util.numpy_support import numpy_to_vtk

        actor = mesh.actor
        mapper = actor.GetMapper()
        dataset = mapper.GetInput()
        target = dataset.GetPointData() if point_data else dataset.GetCellData()
        rgba = np.ascontiguousarray(colors, dtype=np.uint8)
        array = numpy_to_vtk(rgba, deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
        array.SetName("ALDScalarRGBA")
        array.SetNumberOfComponents(4)
        target.SetScalars(array)
        target.SetActiveScalars("ALDScalarRGBA")
        mapper.ScalarVisibilityOn()
        mapper.SetColorModeToDirectScalars()
        if point_data:
            mapper.SetScalarModeToUsePointData()
        else:
            mapper.SetScalarModeToUseCellData()
        dataset.Modified()
        mapper.Modified()
        actor.Modified()

    def _apply_scalar_overlay_colors(self, mesh, display_mesh) -> bool:
        try:
            scalar_values, vmin, vmax = self._cached_gradient_values_for_vertices(display_mesh)
            if scalar_values.size == 0 or not np.isfinite(scalar_values).any():
                return False
            scalar_values = np.nan_to_num(scalar_values.astype(np.float32, copy=False), nan=vmin, posinf=vmax, neginf=vmin)
            if (
                int(getattr(display_mesh, "n_points", 0) or 0) > 300_000
            ):
                return self._apply_scalar_cell_colors(mesh, display_mesh, scalar_values, vmin, vmax)
            colors = self._rgba_from_scalar_values(scalar_values, vmin, vmax, self._active_scalar_cmap())
            self._set_direct_rgba_colors(mesh, colors, point_data=True)
            return True
        except Exception:
            return False

    def _try_fast_scalar_overlay_update(self) -> bool:
        scalar_overlay_enabled = (
            getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False)
        )
        if not scalar_overlay_enabled or not self._gradient_data_available():
            return False
        if self.current_mesh is None or self.current_vedo_mesh is None:
            return False
        if getattr(self, "current_region_mesh_actors", None):
            return False
        if self._sequential_overlay_for_display() is not None:
            return False
        try:
            if not self._apply_scalar_overlay_colors(self.current_vedo_mesh, self.current_mesh):
                return False
            self.plotter.render()
            self._refresh_embedded_preview()
            return True
        except Exception:
            return False

    def _apply_scalar_cell_colors(self, mesh, display_mesh, scalar_values: np.ndarray, vmin: float, vmax: float) -> bool:
        try:
            face_count = int(mesh.ncells)
            if face_count <= 0:
                return False
            palette_hex = tuple(self._active_scalar_cmap())
            cache_key = (
                self._scalar_field_cache_key(display_mesh),
                face_count,
                round(float(vmin), 9),
                round(float(vmax), 9),
                palette_hex,
            )
            cached_key = getattr(self, "_scalar_cell_color_cache_key", None)
            colors = getattr(self, "_scalar_cell_color_cache_value", None) if cached_key == cache_key else None
            if colors is None:
                faces = np.asarray(display_mesh.faces.reshape((-1, 4))[:, 1:4], dtype=np.int64)
                face_values = scalar_values[faces].mean(axis=1)
                colors = self._rgba_from_scalar_values(face_values, vmin, vmax, list(palette_hex))
                self._scalar_cell_color_cache_key = cache_key
                self._scalar_cell_color_cache_value = colors
            self._set_direct_rgba_colors(mesh, colors, point_data=False)
            return True
        except Exception:
            return False

    def _apply_matte_to_hex(self, color: str) -> str:
        if not bool(getattr(self, "matte_enabled", False)):
            return color
        strength = max(0.0, min(100.0, float(getattr(self, "matte_strength", 35)))) / 100.0
        raw = str(color).strip().lstrip("#")
        if len(raw) != 6:
            return color
        try:
            r, g, b = (int(raw[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
            h, s, v = colorsys.rgb_to_hsv(r, g, b)
            s *= 1.0 - (0.65 * strength)
            v *= 1.0 - (0.18 * strength)
            r2, g2, b2 = colorsys.hsv_to_rgb(h, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
            return "#{:02X}{:02X}{:02X}".format(
                int(round(max(0.0, min(1.0, r2)) * 255)),
                int(round(max(0.0, min(1.0, g2)) * 255)),
                int(round(max(0.0, min(1.0, b2)) * 255)),
            )
        except Exception:
            return color

    def _region_invisibility(self, region: dict) -> int:
        if "invisibility" in region:
            return max(0, min(100, int(region.get("invisibility", 0))))
        if bool(region.get("hidden", False)):
            return 100
        if bool(region.get("transparent", False)):
            return 70
        return 0

    def _region_overlay_for_display(self) -> dict | None:
        overlay = getattr(self.current_model, "overlay_info", None)
        if not isinstance(overlay, dict) or overlay.get("mode") != "regions":
            return None
        regions = overlay.get("regions", [])
        if not regions:
            return None
        return overlay

    def _sequential_overlay_for_display(self) -> dict | None:
        overlay = getattr(self.current_model, "overlay_info", None)
        if not isinstance(overlay, dict) or overlay.get("mode") not in {"Hybrid", "Fusion", "Fusion Studio"}:
            return None
        structures = overlay.get("structures", [])
        if not structures:
            return None
        return overlay

    def _add_region_actor_meshes(self, display_mesh) -> bool:
        self.current_region_vedo_meshes = []
        self.current_region_mesh_actors = []
        overlay = self._region_overlay_for_display()
        scalar_overlay_enabled = (
            getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False)
        )
        if overlay is None or scalar_overlay_enabled:
            return False
        regions = overlay.get("regions", [])
        if not any(self._region_invisibility(region) > 0 for region in regions):
            return False
        try:
            import vedo
            face_count = int(display_mesh.n_cells)
            any_added = False
            for index, region in enumerate(regions):
                start = max(0, min(int(region.get("start", 0)), face_count))
                end = max(start, min(int(region.get("end", start)), face_count))
                if end <= start:
                    continue
                invisibility = self._region_invisibility(region)
                opacity = max(0.0, min(1.0, (100.0 - float(invisibility)) / 100.0))
                if opacity <= 0.0:
                    continue
                color = str(region.get("color") or REGION_RENDER_COLORS[index % len(REGION_RENDER_COLORS)])
                cells = np.arange(start, end, dtype=np.int64)
                part = display_mesh.extract_cells(cells).extract_surface(algorithm="dataset_surface").triangulate().clean()
                if part.n_points <= 0 or part.n_cells <= 0:
                    continue
                region_mesh = vedo.Mesh(part, c=color, alpha=opacity)
                self._style_main_mesh_actor(region_mesh.actor)
                prop = region_mesh.actor.GetProperty()
                prop.SetOpacity(opacity)
                self.plotter.add(region_mesh)
                self.current_region_vedo_meshes.append(region_mesh)
                self.current_region_mesh_actors.append(region_mesh.actor)
                any_added = True
            return any_added
        except Exception:
            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            try:
                self.plotter.clear()
            except Exception:
                pass
            return False

    def _apply_region_cell_colors(self, mesh) -> bool:
        overlay = self._region_overlay_for_display()
        if overlay is None:
            return False
        regions = overlay.get("regions", [])
        try:
            import pyvista as pv

            face_count = int(mesh.ncells)
            colors = np.zeros((face_count, 4), dtype=np.uint8)
            colors[:, :] = np.array([95, 127, 115, 255], dtype=np.uint8)
            for index, region in enumerate(regions):
                start = max(0, min(int(region.get("start", 0)), face_count))
                end = max(start, min(int(region.get("end", start)), face_count))
                if end <= start:
                    continue
                color = str(region.get("color") or REGION_RENDER_COLORS[index % len(REGION_RENDER_COLORS)])
                rgb = np.rint(np.asarray(pv.Color(color).float_rgb, dtype=float) * 255.0).astype(np.uint8)
                colors[start:end, :3] = rgb
                invisibility = self._region_invisibility(region)
                colors[start:end, 3] = int(round(255.0 * (100 - invisibility) / 100.0))
            mesh.cellcolors = colors
            try:
                prop = mesh.actor.GetProperty()
                prop.SetOpacity(1.0)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _apply_sequential_structure_cell_colors(self, mesh, display_mesh) -> bool:
        overlay = self._sequential_overlay_for_display()
        if overlay is None:
            return False
        structures = overlay.get("structures", [])
        try:
            import pyvista as pv

            face_count = int(mesh.ncells)
            faces = np.asarray(display_mesh.faces.reshape((-1, 4))[:, 1:4], dtype=np.int64)
            points = np.asarray(display_mesh.points, dtype=np.float32)
            centers = points[faces].mean(axis=1)
            axis_index = {"X": 0, "Y": 1, "Z": 2}.get(str(overlay.get("axis", "Z")).upper(), 2)
            bounds = display_mesh.bounds
            lower = float(bounds[axis_index * 2])
            upper = float(bounds[axis_index * 2 + 1])
            span = max(upper - lower, 1e-6)
            coord = np.clip((centers[:, axis_index] - lower) / span, 0.0, 1.0)
            boundaries = np.asarray(overlay.get("boundaries", []), dtype=np.float32)
            region_index = np.searchsorted(boundaries, coord, side="right")
            colors = np.zeros((face_count, 4), dtype=np.uint8)
            colors[:, :] = np.array([95, 127, 115, 255], dtype=np.uint8)
            for index, structure in enumerate(structures):
                mask = region_index == index
                if not np.any(mask):
                    continue
                color = str(structure.get("color") or REGION_RENDER_COLORS[index % len(REGION_RENDER_COLORS)])
                rgb = np.rint(np.asarray(pv.Color(color).float_rgb, dtype=float) * 255.0).astype(np.uint8)
                colors[mask, :3] = rgb
            mesh.cellcolors = colors
            return True
        except Exception:
            return False

    def _add_merge_region_overlay(self) -> None:
        overlay = getattr(self.current_model, "overlay_info", None)
        if not overlay:
            return
        import pyvista as pv

        bounds = self.current_mesh.bounds
        axis = str(overlay.get("axis", "Z")).upper()
        boundaries = overlay.get("boundaries", [])
        palette = ["#D96C6C", "#D9A44C", "#67A86B", "#5F8FD8", "#8B74CC"]
        for index, boundary in enumerate(boundaries):
            color = palette[index % len(palette)]
            if axis == "X":
                x = bounds[0] + (bounds[1] - bounds[0]) * float(boundary)
                guide = pv.Plane(center=(x, (bounds[2] + bounds[3]) * 0.5, (bounds[4] + bounds[5]) * 0.5), direction=(1, 0, 0), i_size=max(bounds[3] - bounds[2], 1e-6), j_size=max(bounds[5] - bounds[4], 1e-6))
            elif axis == "Y":
                y = bounds[2] + (bounds[3] - bounds[2]) * float(boundary)
                guide = pv.Plane(center=((bounds[0] + bounds[1]) * 0.5, y, (bounds[4] + bounds[5]) * 0.5), direction=(0, 1, 0), i_size=max(bounds[1] - bounds[0], 1e-6), j_size=max(bounds[5] - bounds[4], 1e-6))
            else:
                z = bounds[4] + (bounds[5] - bounds[4]) * float(boundary)
                guide = pv.Plane(center=((bounds[0] + bounds[1]) * 0.5, (bounds[2] + bounds[3]) * 0.5, z), direction=(0, 0, 1), i_size=max(bounds[1] - bounds[0], 1e-6), j_size=max(bounds[3] - bounds[2], 1e-6))
            try:
                self.plotter.add_mesh(guide, color=color, opacity=0.12, lighting=False, pickable=False, show_edges=True, edge_color=color, line_width=1.5)
            except Exception:
                pass

    def _clear_gradient_overlays(self) -> None:
        return

    def _refresh_embedded_preview(self) -> None:
        widget = getattr(self, "preview_vtk_widget", None)
        if widget is None:
            return
        try:
            widget.GetRenderWindow().Render()
        except Exception:
            pass
        try:
            widget.update()
        except Exception:
            pass

    def _gradient_data_available(self) -> bool:
        if self.current_model is None or not hasattr(self.current_model, "visualization_field"):
            return False
        field = getattr(self.current_model, "visualization_field", None)
        if isinstance(field, np.ndarray):
            if field.size == 0 or not bool(np.isfinite(field).any()):
                return False
            if field.ndim == 1:
                return len(field) == len(getattr(self.current_model, "vertices", []))
            return field.ndim == 3
        try:
            return bool(np.isfinite(float(field)))
        except (TypeError, ValueError):
            return False

    def _scalar_field_cache_key(self, display_mesh) -> tuple[int, int, int, int]:
        field = getattr(self.current_model, "visualization_field", None)
        return (
            id(self.current_model),
            id(field),
            id(display_mesh),
            int(getattr(display_mesh, "n_points", 0) or 0),
        )

    def _cached_gradient_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
        cache_key = self._scalar_field_cache_key(display_mesh)
        cached_key = getattr(self, "_scalar_field_cache_key", None)
        cached_value = getattr(self, "_scalar_field_cache_value", None)
        if cached_key == cache_key and cached_value is not None:
            return cached_value
        values = self._gradient_values_for_vertices(np.asarray(display_mesh.points, dtype=np.float32))
        self._scalar_field_cache_key = cache_key
        self._scalar_field_cache_value = values
        return values

    def _mesh_for_display(self):
        if self.current_mesh is None:
            return None
        return self.current_mesh

    def _section_plane_definition(self):
        if self.current_mesh is None:
            return None
        bounds = self.current_mesh.bounds
        axis_map = {
            "X": ((1.0, 0.0, 0.0), bounds[0], bounds[1]),
            "Y": ((0.0, 1.0, 0.0), bounds[2], bounds[3]),
            "Z": ((0.0, 0.0, 1.0), bounds[4], bounds[5]),
        }
        normal, lower, upper = axis_map.get(getattr(self, "section_axis", "Z"), axis_map["Z"])
        center = (lower + upper) * 0.5
        half_span = max((upper - lower) * 0.5, 1e-6)
        position = center + half_span * (float(getattr(self, "section_position", 0)) / 100.0)
        origin = (
            position if normal[0] else (bounds[0] + bounds[1]) * 0.5,
            position if normal[1] else (bounds[2] + bounds[3]) * 0.5,
            position if normal[2] else (bounds[4] + bounds[5]) * 0.5,
        )
        return normal, origin

    def _apply_fast_section_plane(self, render: bool = True) -> bool:
        actors = list(getattr(self, "current_region_mesh_actors", []) or [])
        actor = getattr(self, "current_mesh_actor", None)
        if actor is not None:
            actors.append(actor)
        if not actors:
            return False
        mappers = []
        for item in actors:
            try:
                mapper = item.GetMapper()
            except Exception:
                mapper = None
            if mapper is not None:
                try:
                    mapper.RemoveAllClippingPlanes()
                except Exception:
                    pass
                mappers.append(mapper)
        if not mappers:
            return False
        if not getattr(self, "section_enabled", False):
            if render:
                try:
                    self.plotter.render()
                    self._refresh_embedded_preview()
                except Exception:
                    pass
            return True
        plane_data = self._section_plane_definition()
        if plane_data is None:
            return False
        normal, origin = plane_data
        try:
            import vtk

            for mapper in mappers:
                plane = vtk.vtkPlane()
                plane.SetNormal(*normal)
                plane.SetOrigin(*origin)
                mapper.AddClippingPlane(plane)
            if render:
                self.plotter.render()
                self._refresh_embedded_preview()
            return True
        except Exception:
            return False

    def _section_should_cap_solid(self) -> bool:
        profile = getattr(self.current_model, "profile", None)
        if not isinstance(profile, dict):
            return False
        return float(profile.get("section_cap_solid", 0.0) or 0.0) > 0.5

    def _cap_section_mesh(self, mesh):
        if mesh is None or mesh.n_points == 0:
            return mesh
        try:
            open_edges = mesh.extract_feature_edges(
                boundary_edges=True,
                feature_edges=False,
                manifold_edges=False,
                non_manifold_edges=False,
            )
            if open_edges.n_cells == 0:
                return mesh
        except Exception:
            pass
        try:
            bounds = mesh.bounds
            spans = np.array(
                [bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4]],
                dtype=float,
            )
            hole_size = max(float(np.linalg.norm(spans)) * 2.0, 1.0)
            return mesh.fill_holes(hole_size).triangulate().clean()
        except Exception:
            return mesh

    def _sample_scalar_field_on_vertices(self, field: np.ndarray, vertices: np.ndarray | None = None) -> np.ndarray:
        vertices = np.asarray(self.current_model.vertices if vertices is None else vertices, dtype=np.float32)
        values = np.asarray(field, dtype=np.float32)
        grid_min = np.asarray(self.current_model.grid_min, dtype=np.float32)
        grid_max = np.asarray(self.current_model.grid_max, dtype=np.float32)
        grid_shape = np.asarray(self.current_model.grid_shape, dtype=np.int32)

        span = np.maximum(grid_max - grid_min, 1e-6)
        normalized = np.clip((vertices - grid_min) / span, 0.0, 1.0)
        indices = np.rint(normalized * np.maximum(grid_shape - 1, 1)).astype(np.int32)
        return values[indices[:, 0], indices[:, 1], indices[:, 2]]

    def _gradient_values_for_vertices(self, vertices: np.ndarray | None = None) -> tuple[np.ndarray, float, float]:
        field = getattr(self.current_model, "visualization_field", None)
        vertices = np.asarray(self.current_model.vertices if vertices is None else vertices, dtype=np.float32)
        if isinstance(field, np.ndarray) and field.ndim == 1 and len(field) == len(vertices):
            values = np.nan_to_num(field.astype(np.float32, copy=False), nan=0.0, posinf=0.0, neginf=0.0)
            vmin = float(np.min(values))
            vmax = float(np.max(values))
        elif isinstance(field, np.ndarray) and field.ndim == 3:
            values = np.nan_to_num(self._sample_scalar_field_on_vertices(field, vertices).astype(np.float32, copy=False), nan=0.0, posinf=0.0, neginf=0.0)
            finite_field = field[np.isfinite(field)]
            vmin = float(np.min(finite_field)) if finite_field.size else 0.0
            vmax = float(np.max(finite_field)) if finite_field.size else 0.0
        else:
            if isinstance(field, np.ndarray):
                scalar = 0.0
            else:
                scalar = float(field if field is not None else 0.0)
            values = np.full(len(vertices), scalar, dtype=np.float32)
            eps = max(abs(scalar) * 1e-6, 1e-6)
            vmin = scalar - eps
            vmax = scalar + eps
        if abs(vmax - vmin) <= 1e-9:
            eps = max(abs(vmax) * 1e-6, 1e-6)
            vmin -= eps
            vmax += eps
        return values, vmin, vmax

    def _update_gradient_overlay_labels(self) -> None:
        return

    def _add_plotly_style_axes_box(self) -> None:
        return

    # ── Lighting ──────────────────────────────────────────────────────────

    def _configure_preview_lights(self) -> None:
        import pyvista as pv

        az_value = self.light_az_slider.value() if hasattr(self, "light_az_slider") else _azimuth_to_slider(45)
        el_value = self.light_el_slider.value() if hasattr(self, "light_el_slider") else _elevation_to_slider(35)
        az = np.radians(_slider_to_azimuth(az_value))
        el = np.radians(_slider_to_elevation(el_value))
        d = 6.0
        kx = d * np.cos(el) * np.cos(az)
        ky = d * np.cos(el) * np.sin(az)
        kz = d * np.sin(el)
        self.key_light = pv.Light(
            position=(kx, ky, kz), focal_point=(0, 0, 0),
            color="white", intensity=1.35 * (self.current_lighting / 100.0),
        )
        self.fill_lights = [
            pv.Light(position=(-kx * 0.6, -ky * 0.6,  kz * 0.4), focal_point=(0, 0, 0),
                     color=(1.0, 1.0, 1.0),  intensity=0.62 * (self.current_lighting / 100.0)),
            pv.Light(position=( ky * 0.4, -kx * 0.4, -kz * 0.3), focal_point=(0, 0, 0),
                     color=(0.92, 0.96, 1.0), intensity=0.42 * (self.current_lighting / 100.0)),
            pv.Light(position=( 0.0,       0.0,      -d * 0.5),   focal_point=(0, 0, 0),
                     color=(1.0, 0.98, 0.95), intensity=0.28 * (self.current_lighting / 100.0)),
        ]
        for light in [self.key_light] + self.fill_lights:
            self.plotter.renderer.AddLight(light)

    def _update_key_light(self, _=None) -> None:
        if self.key_light is None:
            return
        az = np.radians(_slider_to_azimuth(self.light_az_slider.value()))
        el = np.radians(_slider_to_elevation(self.light_el_slider.value()))
        d = 6.0
        self.key_light.position = (
            d * np.cos(el) * np.cos(az),
            d * np.cos(el) * np.sin(az),
            d * np.sin(el),
        )
        self.plotter.render()

    def _set_light_preset(self, az: float, el: float) -> None:
        self.light_az_slider.setValue(_azimuth_to_slider(az))
        self.light_el_slider.setValue(_elevation_to_slider(el))

    # ── Colour ────────────────────────────────────────────────────────────

    def select_color(self) -> None:
        from PySide6.QtWidgets import QColorDialog
        selected = QColorDialog.getColor()
        if not selected.isValid():
            return
        self.current_color = selected.name()
        self._fast_update_color()

    def on_tone_changed(self, value: int) -> None:
        self.current_tone = value
        self._fast_update_color()

    def on_lighting_changed(self, value: int) -> None:
        self.current_lighting = value
        if self.current_mesh is not None:
            self.apply_render_settings(reset_camera=False)

    def on_matte_toggled(self, checked: bool) -> None:
        self.matte_enabled = bool(checked)
        self._refresh_matte_controls()
        if self.current_mesh is not None:
            self.apply_render_settings(reset_camera=False)

    def on_matte_strength_changed(self, value: int) -> None:
        self.matte_strength = int(value)
        self._refresh_matte_controls()
        if self.current_mesh is not None:
            self.apply_render_settings(reset_camera=False)

    def _fast_update_color(self, _=None) -> None:
        render_color = self._apply_matte_to_hex(_compute_display_color(self.current_color, self.current_tone))
        self.color_preview.setStyleSheet(f"background: {render_color}; border: none;")
        if self.current_mesh is None:
            return
        scalar_overlay_enabled = (
            getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False)
        )
        if scalar_overlay_enabled and self._gradient_data_available():
            self.apply_render_settings(reset_camera=False)
            return
        if self._region_colored_render_active():
            self.apply_render_settings(reset_camera=False)
            return
        if self.current_mesh_actor is None:
            return
        roughness = self.roughness_slider.value() / 100.0
        metallic  = self.metallic_slider.value()  / 100.0
        import pyvista as pv

        rgb = pv.Color(render_color).float_rgb
        if self.current_vedo_mesh is not None:
            try:
                self.current_vedo_mesh.c(render_color)
            except Exception:
                pass
        prop = self.current_mesh_actor.GetProperty()
        try:
            prop.SetInterpolationToPBR()
        except Exception:
            pass
        prop.SetColor(*rgb)
        prop.SetRoughness(roughness)
        prop.SetMetallic(metallic)
        self.plotter.render()

    def _region_colored_render_active(self) -> bool:
        overlay = getattr(self.current_model, "overlay_info", None)
        return isinstance(overlay, dict) and overlay.get("mode") == "regions"

    # ── Viewport export ───────────────────────────────────────────────────

    def export_viewport(self, fmt: str, filepath: str) -> None:
        """Save the current 3-D viewport to a PNG, JPEG or SVG file."""
        import vtk as _vtk
        render_window = self.plotter.window
        render_window.Render()
        if fmt.upper() in {"SVG", "PDF", "PS", "EPS"}:
            exporter = _vtk.vtkGL2PSExporter()
            exporter.SetRenderWindow(render_window)
            fmt_map = {"SVG": 0, "PDF": 2, "PS": 3, "EPS": 4}
            exporter.SetFileFormat(fmt_map.get(fmt.upper(), 0))
            # vtkGL2PSExporter appends the extension itself — strip it
            base = filepath
            for ext in (".svg", ".pdf", ".ps", ".eps"):
                if base.lower().endswith(ext):
                    base = base[: -len(ext)]
                    break
            exporter.SetFilePrefix(base)
            exporter.Write()
        else:
            w2i = _vtk.vtkWindowToImageFilter()
            w2i.SetInput(render_window)
            w2i.SetScale(1)
            w2i.ReadFrontBufferOff()
            w2i.Update()
            if fmt.upper() == "JPEG":
                writer = _vtk.vtkJPEGWriter()
                writer.SetQuality(95)
            else:
                writer = _vtk.vtkPNGWriter()
            writer.SetFileName(filepath)
            writer.SetInputConnection(w2i.GetOutputPort())
            writer.Write()

    def open_export_dialog(self) -> None:
        """Show format picker then file-save dialog and export the viewport."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QRadioButton, QVBoxLayout
        if self.current_mesh is None:
            self.status.setText("Generate a model first before exporting.")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Export Viewport")
        dlg.setFixedWidth(240)
        v = QVBoxLayout(dlg)
        v.setSpacing(6)
        v.addWidget(QLabel("Choose export format:"))
        rb_png  = QRadioButton("PNG")
        rb_jpg  = QRadioButton("JPEG")
        rb_svg  = QRadioButton("SVG")
        rb_png.setChecked(True)
        v.addWidget(rb_png)
        v.addWidget(rb_jpg)
        v.addWidget(rb_svg)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        v.addWidget(btns)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        fmt = "PNG" if rb_png.isChecked() else ("JPEG" if rb_jpg.isChecked() else "SVG")
        ext_map = {"PNG": "PNG Files (*.png)", "JPEG": "JPEG Files (*.jpg)", "SVG": "SVG Files (*.svg)"}
        from PySide6.QtWidgets import QFileDialog
        filepath, _ = QFileDialog.getSaveFileName(self, "Export Viewport", f"viewport.{fmt.lower()}", ext_map[fmt])
        if not filepath:
            return
        try:
            self.export_viewport(fmt, filepath)
            self.status.setText(f"Exported: {filepath}")
        except Exception as exc:
            self.status.setText(f"Export failed: {exc}")

    # ── Compare windows ───────────────────────────────────────────────────

    def _close_compare_windows(self) -> None:
        for window in self.compare_windows:
            try:
                window.close()
            except Exception:
                pass
        self.compare_windows = []

    def _open_single_renderer(self, factory) -> None:
        try:
            win = factory()
            win.move(self.x() + 80, self.y() + 80)
            win.show()
            self.compare_windows.append(win)
        except Exception as exc:
            self.status.setText(str(exc))

    def show_vedo(self) -> None:
        if self.current_model is None:
            self.status.setText(self.tr("gen_first")); return
        from .compare_windows import _VedoCompareWindow

        vertices = np.asarray(self.current_model.vertices, dtype=float)
        faces    = np.asarray(self.current_model.faces,    dtype=int)
        self._open_single_renderer(lambda: _VedoCompareWindow(
            "Vedo Preview", vertices, faces,
            self.current_color, self.current_tone,
            self.roughness_slider.value(), self.metallic_slider.value(),
            self.light_az_slider.value(), self.light_el_slider.value(),
            getattr(self.current_model, "visualization_field", None),
            getattr(self.current_model, "visualization_label", None),
            getattr(self.current_model, "grid_min", None),
            getattr(self.current_model, "grid_max", None),
            getattr(self.current_model, "grid_shape", None),
        ))

    def compare_renderers(self) -> None:
        if self.current_model is None or self.current_mesh is None:
            self.status.setText(self.tr("gen_first"))
            return
        self._close_compare_windows()
        from .compare_windows import _VedoCompareWindow

        vertices = np.asarray(self.current_model.vertices, dtype=float)
        faces    = np.asarray(self.current_model.faces, dtype=int)
        window_factories = [
            lambda: _VedoCompareWindow(
                "Vedo Preview", vertices, faces,
                self.current_color, self.current_tone,
                self.roughness_slider.value(), self.metallic_slider.value(),
                self.light_az_slider.value(), self.light_el_slider.value(),
                getattr(self.current_model, "visualization_field", None),
                getattr(self.current_model, "visualization_label", None),
                getattr(self.current_model, "grid_min", None),
                getattr(self.current_model, "grid_max", None),
                getattr(self.current_model, "grid_shape", None),
            ),
        ]
        errors = []
        opened_count = 0
        for index, factory in enumerate(window_factories):
            try:
                window = factory()
                window.move(self.x() + 60 + (opened_count * 40), self.y() + 60 + (opened_count * 40))
                window.show()
                self.compare_windows.append(window)
                opened_count += 1
            except Exception as exc:
                errors.append(str(exc))
        from localization import TEXTS
        if opened_count == 0:
            detail = errors[0] if errors else "Visualization windows could not be created."
            self.status.setText(detail)
            return
        if errors:
            self.status.setText(f"Opened {opened_count} visualization windows. Some failed: {errors[0]}")
            return
            self.status.setText(TEXTS[self.current_language].get("compare_opened", "Renderer comparison windows opened."))
