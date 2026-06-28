

import importlib

import numpy as np
from PySide6.QtWidgets import QMenu


from .custom_widgets import (
    _compute_display_color,
)
from constants import (
    RENDER_AXIS_TEXT_SCALE,
    RENDER_AXIS_LABEL_SIZE,
    RENDER_AXIS_TICK_LENGTH,
    RENDER_AXIS_TITLE_SIZE,
    RENDER_CAMERA_CENTER_EPSILON,
)
from ui_components.render_camera_constants import (
    CAD_RENDER_MODES,
    ISO_CAMERA_VIEW,
    ORTHOGRAPHIC_CAMERA_VIEWS,
)
from ui_components.scalar_overlay_policy_constants import SCALAR_OVERLAY_NO_FIELD_TOOLTIP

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

SCALAR_BAR_FONT_OPTIONS = (
    ("times", "Times New Roman", ("times.ttf", "timesnewroman.ttf")),
    ("cambria", "Cambria", ("cambria.ttc", "cambria.ttf")),
    ("calibri", "Calibri", ("calibri.ttf",)),
    ("arial", "Arial", ("arial.ttf",)),
    ("segoe", "Segoe UI", ("segoeui.ttf",)),
    ("georgia", "Georgia", ("georgia.ttf",)),
    ("garamond", "Garamond", ("gara.ttf", "garamond.ttf")),
    ("palatino", "Palatino Linotype", ("pala.ttf", "palatino.ttf")),
    ("courier", "Courier New", ("cour.ttf", "courier.ttf")),
    ("consolas", "Consolas", ("consola.ttf",)),
)

SCALAR_BAR_TEXT_COLORS = (
    ("charcoal", "Charcoal", "#2A2A2A"),
    ("black", "Black", "#000000"),
    ("slate", "Slate", "#334155"),
    ("navy", "Navy", "#1E3A5F"),
    ("graphite", "Graphite", "#4B5563"),
    ("maroon", "Maroon", "#7F1D1D"),
    ("forest", "Forest", "#14532D"),
    ("white", "White", "#FFFFFF"),
)

class RenderCameraSceneMixin:
        @staticmethod
        def _bounds_center(bounds: tuple[float, ...]) -> np.ndarray:
            return np.asarray(
                ((bounds[0] + bounds[1]) / 2.0, (bounds[2] + bounds[3]) / 2.0, (bounds[4] + bounds[5]) / 2.0),
                dtype=float,
            )

        @staticmethod
        def _unit_vector(values) -> np.ndarray:
            vector = np.asarray(values, dtype=float)
            norm = float(np.linalg.norm(vector))
            if norm <= RENDER_CAMERA_CENTER_EPSILON:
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
            center = self._bounds_center(b)
            position = np.asarray(cam.GetPosition(), dtype=float)
            normal = self._unit_vector(position - center)
            up = self._unit_vector(cam.GetViewUp())
            if np.linalg.norm(normal) <= RENDER_CAMERA_CENTER_EPSILON or np.linalg.norm(up) <= RENDER_CAMERA_CENTER_EPSILON:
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
            if np.linalg.norm(front_n) <= RENDER_CAMERA_CENTER_EPSILON or np.linalg.norm(front_up) <= RENDER_CAMERA_CENTER_EPSILON:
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

        def _sync_camera_pivot_to_bounds(self, bounds: tuple[float, ...]) -> None:
            cam = self.plotter.renderer.GetActiveCamera()
            center = self._bounds_center(bounds)
            previous = np.asarray(cam.GetFocalPoint(), dtype=float)
            delta = center - previous
            if float(np.linalg.norm(delta)) <= RENDER_CAMERA_CENTER_EPSILON:
                return
            position = np.asarray(cam.GetPosition(), dtype=float) + delta
            cam.SetFocalPoint(*center)
            cam.SetPosition(float(position[0]), float(position[1]), float(position[2]))
            cam.SetWindowCenter(0.0, 0.0)
            try:
                self.plotter.renderer.ResetCameraClippingRange(*bounds)
            except Exception:
                self.plotter.renderer.ResetCameraClippingRange()

        def _finish_render_view(self, reset_camera: bool, bounds: tuple[float, ...]) -> None:
            if reset_camera:
                self.set_camera_view(ISO_CAMERA_VIEW)
                return
            self._sync_camera_pivot_to_bounds(bounds)
            self._apply_camera_projection_policy(ISO_CAMERA_VIEW, bounds)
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
                text_scale=RENDER_AXIS_TEXT_SCALE,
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
                xtick_length=RENDER_AXIS_TICK_LENGTH,
                ytick_length=RENDER_AXIS_TICK_LENGTH,
                ztick_length=RENDER_AXIS_TICK_LENGTH,
                xlabel_size=RENDER_AXIS_LABEL_SIZE,
                ylabel_size=RENDER_AXIS_LABEL_SIZE,
                zlabel_size=RENDER_AXIS_LABEL_SIZE,
                xtitle_size=RENDER_AXIS_TITLE_SIZE,
                ytitle_size=RENDER_AXIS_TITLE_SIZE,
                ztitle_size=RENDER_AXIS_TITLE_SIZE,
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

        def _cad_render_mode_active(self) -> bool:
            return getattr(self, "current_mode", None) in CAD_RENDER_MODES

        def _camera_view_uses_parallel_projection(self, view_name: str) -> bool:
            return view_name in ORTHOGRAPHIC_CAMERA_VIEWS or (
                view_name == ISO_CAMERA_VIEW and self._cad_render_mode_active()
            )

        def _apply_camera_projection_policy(self, view_name: str, bounds: tuple[float, ...]) -> bool:
            cam = self.plotter.renderer.GetActiveCamera()
            use_parallel = self._camera_view_uses_parallel_projection(view_name)
            if use_parallel:
                cam.ParallelProjectionOn()
                cam.SetParallelScale(self._camera_parallel_scale(bounds, view_name))
            else:
                cam.ParallelProjectionOff()
            return use_parallel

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
            is_orthographic_view = self._apply_camera_projection_policy(view_name, b)
            try:
                self.plotter.renderer.ResetCamera(*b)
            except Exception:
                try:
                    self.plotter.renderer.ResetCamera()
                except Exception:
                    pass
            if is_orthographic_view:
                self._apply_camera_projection_policy(view_name, b)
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

        def _clear_render_scene(self) -> None:
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            for actor_name in (
                "current_scalar_actor",
                "current_scalarbar_actor",
                "current_mesh_actor",
                "current_axes_actor",
                "current_section_cap_actor",
                "current_trap_overlay_actor",
            ):
                actor = getattr(self, actor_name, None)
                if renderer is not None and actor is not None:
                    try:
                        renderer.RemoveActor(actor)
                    except Exception:
                        pass
                    try:
                        renderer.RemoveActor2D(actor)
                    except Exception:
                        pass
                setattr(self, actor_name, None)
            if renderer is not None:
                for actor in list(getattr(self, "current_region_mesh_actors", []) or []):
                    try:
                        renderer.RemoveActor(actor)
                    except Exception:
                        pass
                try:
                    renderer.RemoveAllViewProps()
                except Exception:
                    pass
            try:
                self.plotter.clear()
            except Exception:
                pass
            self.current_vedo_mesh = None
            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            self.current_scalar_actor = None
            self.current_scalarbar_actor = None
            self.current_section_cap_actor = None
            self._rendered_display_mesh_id = None

        def _try_update_existing_actor(self, display_mesh, render_color: str, reset_camera: bool) -> bool:
            if reset_camera or display_mesh is None:
                return False
            if getattr(self, "current_vedo_mesh", None) is None or getattr(self, "current_mesh_actor", None) is None:
                return False
            if getattr(self, "_rendered_display_mesh_id", None) != id(display_mesh):
                return False
            if getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False):
                return False
            if getattr(self, "designer_render_enabled", False) or getattr(self, "section_enabled", False):
                return False
            if getattr(self, "current_region_vedo_meshes", None) or getattr(self, "current_region_mesh_actors", None):
                return False
            if isinstance(getattr(getattr(self, "current_model", None), "wall_layer_parts", None), dict):
                return False
            overlay = getattr(getattr(self, "current_model", None), "overlay_info", None)
            if isinstance(overlay, dict) and overlay.get("regions"):
                return False
            try:
                self.current_vedo_mesh.c(render_color)
                self._style_main_mesh_actor(self.current_mesh_actor)
                self.plotter.render()
                self._refresh_embedded_preview()
                return True
            except Exception:
                return False

        def apply_render_settings(self, reset_camera: bool) -> None:
            if self.current_mesh is None:
                return
            render_color = self._apply_matte_to_hex(_compute_display_color(self.current_color, self.current_tone))
            self.color_preview.setStyleSheet(f"background: {render_color}; border: none;")
            self.preview_hint.hide()

            display_mesh = self._mesh_for_display()
            if self._try_update_existing_actor(display_mesh, render_color, reset_camera):
                return

            self._clear_render_scene()
            self.plotter.renderer.RemoveAllLights()
            self.plotter.renderer.SetBackground(0.965, 0.972, 0.965)
            if getattr(self, "designer_render_enabled", False):
                try:
                    self._configure_preview_lights()
                except Exception:
                    pass

            if display_mesh is None or display_mesh.n_points == 0:
                self.plotter.render()
                self._refresh_embedded_preview()
                return

            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            scalar_overlay_enabled = (
                getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False)
            ) and not self._physical_core_material_overlay_active()
            if scalar_overlay_enabled:
                if self._add_scalar_actor_direct(display_mesh):
                    self.current_vedo_mesh = None
                    self.current_axes_actor = None
                    self._apply_fast_section_plane(render=False)
                    self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))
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
                self._add_designer_axes_if_enabled()
                self._apply_fast_section_plane(render=False)
                self._add_merge_region_overlay()
                self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))
                return

            if self._add_wall_layer_actor_meshes():
                self.current_vedo_mesh = self.current_region_vedo_meshes[0] if self.current_region_vedo_meshes else None
                self.current_mesh_actor = None
                self.current_axes_actor = None
                self._add_designer_axes_if_enabled()
                self._apply_fast_section_plane(render=False)
                self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))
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
            self._rendered_display_mesh_id = id(display_mesh)
            self.current_axes_actor = None
            self._add_designer_axes_if_enabled()
            self._apply_fast_section_plane(render=False)
            self._add_merge_region_overlay()

            self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))

            if getattr(self, "current_mode", None) == "Texture Studio" and getattr(self, "selection_controller", None) is not None:
                self.selection_controller.set_mesh(self.current_mesh)

        def _style_main_mesh_actor(self, actor) -> None:
            prop = actor.GetProperty()
            if getattr(self, "designer_render_enabled", False):
                try:
                    prop.SetInterpolationToPBR()
                    prop.SetRoughness(0.58)
                    prop.SetMetallic(0.03)
                except Exception:
                    pass
                return
            prop.SetInterpolationToFlat()
            prop.SetAmbient(0.58)
            prop.SetDiffuse(0.58)
            prop.SetSpecular(0.02)
            prop.SetSpecularPower(6)

        def _add_wall_layer_actor_meshes(self) -> bool:
            model = getattr(self, "current_model", None)
            parts = getattr(model, "wall_layer_parts", None)
            if not isinstance(parts, dict) or not parts:
                return False
            if self._physical_core_material_overlay_active():
                return False
            if getattr(self, "gradient_enabled", False) or getattr(self, "field_view_enabled", False):
                return False
            try:
                import pyvista as pv
                import vedo

                colors = {"outer": "#3A6DB5", "core": "#C98035"}
                any_added = False
                for key in ("outer", "core"):
                    part = parts.get(key)
                    if not part:
                        continue
                    vertices = np.asarray(part.get("vertices"), dtype=float)
                    faces = np.asarray(part.get("faces"), dtype=np.int32)
                    if vertices.size == 0 or faces.size == 0:
                        continue
                    padding = np.full((len(faces), 1), 3)
                    mesh_data = pv.PolyData(vertices, np.hstack([padding, faces]).flatten())
                    layer_mesh = vedo.Mesh(mesh_data, c=colors.get(key, "#6E8F5B"), alpha=1.0)
                    self._apply_physical_core_material_colors(layer_mesh, mesh_data)
                    self._style_main_mesh_actor(layer_mesh.actor)
                    self.plotter.add(layer_mesh)
                    self.current_region_vedo_meshes.append(layer_mesh)
                    self.current_region_mesh_actors.append(layer_mesh.actor)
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

        def _add_designer_axes_if_enabled(self) -> None:
            if not getattr(self, "designer_render_enabled", False):
                return
            mesh = self.current_vedo_mesh
            if mesh is None:
                meshes = getattr(self, "current_region_vedo_meshes", []) or []
                mesh = meshes[0] if meshes else None
            if mesh is None:
                return
            try:
                import vedo

                self.current_axes_actor = self._make_numbered_axes(vedo, mesh)
                self.plotter.add(self.current_axes_actor)
            except Exception:
                self.current_axes_actor = None

        def _add_scalar_actor_direct(self, display_mesh) -> bool:
            if not self._gradient_data_available():
                self.status.setText(SCALAR_OVERLAY_NO_FIELD_TOOLTIP)
                return False
            try:
                import vtk

                numpy_to_vtk = getattr(importlib.import_module("vtk.util.numpy_support"), "numpy_to_vtk")

                scalar_values, vmin, vmax = self._cached_gradient_values_for_vertices(display_mesh)
                if scalar_values.size == 0 or not np.isfinite(scalar_values).any():
                    self.status.setText("Scalar field is empty.")
                    return False
                mesh = display_mesh.copy(deep=False)
                try:
                    mesh.clear_data()
                except Exception:
                    try:
                        mesh.clear_point_data()
                        mesh.clear_cell_data()
                    except Exception:
                        pass
                values = np.nan_to_num(
                    scalar_values.astype(np.float32, copy=False),
                    nan=vmin,
                    posinf=vmax,
                    neginf=vmin,
                )
                scalar_array = numpy_to_vtk(np.ascontiguousarray(values, dtype=np.float32), deep=True)
                scalar_array.SetName("ALDScalar")
                mesh.GetPointData().SetScalars(scalar_array)
                mesh.GetPointData().SetActiveScalars("ALDScalar")
                lut = self._vtk_lookup_table(self._active_scalar_cmap(), vmin, vmax)
                mapper = vtk.vtkPolyDataMapper()
                mapper.SetInputData(mesh)
                mapper.ScalarVisibilityOn()
                mapper.SetLookupTable(lut)
                mapper.SetScalarRange(float(vmin), float(vmax))
                mapper.SetColorModeToMapScalars()
                mapper.SetScalarModeToUsePointData()
                actor = vtk.vtkActor()
                actor.SetMapper(mapper)
                self._style_main_mesh_actor(actor)
                self.plotter.renderer.AddActor(actor)
                self.current_mesh_actor = actor
                self.current_scalar_actor = actor
                _field, label = self._active_scalar_field()
                self.current_scalarbar_actor = self._add_vtk_scalarbar(lut, label, vmin, vmax)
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
            try:
                lut.SetRampToLinear()
                lut.SetScaleToLinear()
                lut.SetAlphaRange(1.0, 1.0)
                lut.SetNanColor(0.72, 0.72, 0.72, 1.0)
            except Exception:
                pass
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

        def _add_vtk_scalarbar(
            self, lut, title: str | None, vmin: float = 0.0, vmax: float = 1.0
        ):
            import vtk

            scalarbar = vtk.vtkScalarBarActor()
            scalarbar.SetLookupTable(lut)
            scalarbar.SetTitle(str(title or ("Field" if getattr(self, "field_view_enabled", False) else "Gradient")))
            scalarbar.SetNumberOfLabels(6)
            scalarbar.SetLabelFormat(self._scalar_bar_label_format(vmin, vmax))
            try:
                scalarbar.SetMaximumNumberOfColors(max(int(lut.GetNumberOfTableValues()), 2))
            except Exception:
                pass
            scalarbar.SetMaximumWidthInPixels(85)
            scalarbar.SetMaximumHeightInPixels(260)
            scalarbar.SetPosition(0.86, 0.17)
            scalarbar.SetWidth(0.12)
            scalarbar.SetHeight(0.60)
            try:
                scalarbar.DrawFrameOff()
            except Exception:
                pass
            try:
                scalarbar.UnconstrainedFontSizeOn()
            except Exception:
                pass
            for method_name, value in (
                ("SetBarRatio", 0.34),
                ("SetTitleRatio", 0.12),
                ("SetTextPad", 4),
            ):
                try:
                    getattr(scalarbar, method_name)(value)
                except Exception:
                    pass
            self._apply_scalar_bar_font_style(scalarbar)
            self.plotter.renderer.AddActor2D(scalarbar)
            return scalarbar

        @staticmethod
        def _scalar_bar_label_format(vmin: float, vmax: float) -> str:
            span = abs(float(vmax) - float(vmin))
            if span == 0.0 or not np.isfinite(span):
                return "%.2f"
            if span < 0.001:
                return "%.5f"
            if span < 0.01:
                return "%.4f"
            if span < 0.1:
                return "%.3f"
            if span < 10.0:
                return "%.2f"
            if span < 100.0:
                return "%.1f"
            return "%.0f"
