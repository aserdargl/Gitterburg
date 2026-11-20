from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ui_components.render_host import RenderControlsHost, RenderDisplayHost, RenderViewportHost


from services.render_scheduler import request_plotter_render

import logging


import importlib
from services.generation_display_timing import current_display_timing, display_step
from services.mesh_workbench_constants import MESH_MODE

import numpy as np
from PySide6.QtWidgets import QMenu

from constants import (
    RENDER_AXIS_TEXT_SCALE,
    RENDER_AXIS_LABEL_SIZE,
    RENDER_AXIS_TICK_LENGTH,
    RENDER_AXIS_TITLE_ITALIC,
    RENDER_AXIS_TITLE_SIZE,
    RENDER_CAMERA_CENTER_EPSILON,
)
from ui_components.camera_view_orientation import camera_vectors
from ui_components.render_camera_constants import (
    CAMERA_VIEW_AXIS_NAMES,
    ISO_CAMERA_VIEW,
    ORTHO_CAMERA_VIEW,
)
from ui_components.render_style_constants import (
    MATERIAL_OPACITY_DEFAULT,
    MATERIAL_OPACITY_MAX,
    MATERIAL_OPACITY_MIN,
    SCALAR_ARRAY_NAME,
    SCALAR_BAR_DEFAULT_PRECISION,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_OPACITY,
    SURFACE_MESH_EDGE_LINE_WIDTH,
    TETRA_SECTION_EDGE_COLOR,
    TETRA_SECTION_EDGE_LINE_WIDTH,
    TETRA_SECTION_EDGE_OPACITY,
    TETRA_VOLUME_DEFAULT_COLOR,
)
from ui_components.render_lighting import main_material_lighting
from ui_components.main_renderer_defaults import restore_main_renderer_defaults
from ui_components.render_mesh_factory import create_render_mesh
from ui_components.scalar_overlay_policy_constants import SCALAR_OVERLAY_NO_FIELD_TOOLTIP
from ui_components.scalar_bar_title_editor import scalar_bar_title
from ui_components.scalar_bar_interaction_filter import scalar_bar_label_format, scalar_bar_position
from services.solid_surface_reference import mesh_surface_reference, surface_reference_toward_view
from services.surface_interaction_constants import (
    SURFACE_SELECT_MODE_CLOSED_STATUS,
    SURFACE_SELECT_MODE_STATUS,
    SURFACE_SELECTED_STATUS,
    SURFACE_SELECTION_ERROR_STATUS,
)


logger = logging.getLogger(__name__)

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

        def _sync_view_button_states(self: "RenderControlsHost", view_name: str) -> None:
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
                "Right": "X", "Side": "X", "X": "X", "X'": "X'",
                "Front": "Y", "Back": "Y'",
                "Y": "Y",
                "Y'": "Y'",
                "R-Side": "X", "L-Side": "X'", "Top": "Z",
                "Z": "Z",
                "Bottom": "Z'",
                "Z'": "Z'",
            }.get(view_name)
            if hasattr(self, "axis_view_buttons"):
                for name, button in self.axis_view_buttons.items():
                    button.blockSignals(True)
                    button.setChecked(name == axis_active)
                    button.blockSignals(False)

        @staticmethod
        def _camera_view_alias(view_name: str) -> str:
            return CAMERA_VIEW_AXIS_NAMES.get(view_name, view_name)

        def _custom_camera_vectors(self, view_name: str):
            axis_name = self._camera_view_alias(view_name)
            base_name = {"X": "Side", "X'": "Side", "Y": "Front", "Y'": "Front", "Z": "Top", "Z'": "Top"}.get(axis_name)
            base = getattr(self, "custom_camera_views", {}).get(base_name)
            if base is None:
                return None
            normal, up = base
            if axis_name in {"X'", "Y'", "Z'"}:
                normal = -normal
            if axis_name == "Z'":
                up = -up
            return normal, up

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
            topology = getattr(self, "topology_workspace", None)
            if self.current_mode == "Topology Optimization" and topology is not None and topology.viewport.mesh is not None:
                return tuple(float(value) for value in topology.viewport.mesh.bounds)
            mesh_grid = self._mesh_workbench_grid()
            if mesh_grid is not None:
                return tuple(float(value) for value in mesh_grid.bounds)
            chunked_bounds = self._chunked_camera_bounds()
            if chunked_bounds is not None:
                return chunked_bounds
            actor_bounds = self._visible_actor_bounds()
            if actor_bounds is not None:
                return actor_bounds
            return tuple(float(v) for v in self.current_mesh.bounds)

        def _visible_actor_bounds(self) -> tuple[float, ...] | None:
            actors = [getattr(self, "current_mesh_actor", None)]
            actors.extend(getattr(self, "current_region_mesh_actors", []) or [])
            bounds = [actor.GetBounds() for actor in actors if actor is not None]
            if not bounds:
                return None
            values = np.asarray(bounds, dtype=float)
            if values.shape[1] != 6 or not np.all(np.isfinite(values)):
                return None
            return (
                float(np.min(values[:, 0])), float(np.max(values[:, 1])),
                float(np.min(values[:, 2])), float(np.max(values[:, 3])),
                float(np.min(values[:, 4])), float(np.max(values[:, 5])),
            )

        def _chunked_camera_bounds(self) -> tuple[float, ...] | None:
            parts = getattr(self, "current_mesh_parts", ())
            model = getattr(self, "current_model", None)
            if len(parts) <= 1 or not getattr(model, "mesh_chunks", ()):
                return None
            bounds = np.asarray([part.bounds for part in parts], dtype=float)
            return (
                float(np.min(bounds[:, 0])), float(np.max(bounds[:, 1])),
                float(np.min(bounds[:, 2])), float(np.max(bounds[:, 3])),
                float(np.min(bounds[:, 4])), float(np.max(bounds[:, 5])),
            )

        def _current_camera_vectors(self) -> tuple[np.ndarray, np.ndarray] | None:
            if self.plotter is None or (self.current_mesh is None and self._mesh_workbench_grid() is None):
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
            if view_name not in {"Front", "R-Side", "Top"}:
                return

            menu = QMenu(button)
            action = menu.addAction(f"Default goruntu yap: {view_name}")
            chosen = menu.exec(button.mapToGlobal(pos))
            if chosen is action:
                self._set_custom_camera_default("Side" if view_name == "R-Side" else view_name)

        def rotate_camera_roll(self, angle: float) -> None:
            if self.plotter is None or (
                self.current_mesh is None and self.current_mode != "Topology Optimization" and self._mesh_workbench_grid() is None
            ):
                return
            cam = self.plotter.renderer.GetActiveCamera()
            cam.Roll(float(angle))
            try:
                self.plotter.renderer.ResetCameraClippingRange()
            except Exception:
                logger.warning('Failed to reset camera clipping range', exc_info=True)
            request_plotter_render(self.plotter)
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
            self._hide_origin_reference()
            self._sync_surface_interaction_targets()
            timing = current_display_timing()
            if timing is not None:
                timing.scene_ready = True
            if reset_camera:
                self.set_camera_view(ISO_CAMERA_VIEW)
                return
            self._sync_camera_pivot_to_bounds(bounds)
            self._apply_camera_projection_policy(ISO_CAMERA_VIEW, bounds)
            request_plotter_render(self.plotter)
            self._refresh_embedded_preview()

        def on_surface_mesh_edges_toggled(self, checked: bool) -> None:
            """Called when the preview mesh-line toggle button is pressed."""
            self.surface_mesh_edges_enabled = bool(checked)
            self._set_surface_mesh_edge_buttons_state(bool(checked))
            if getattr(getattr(self, "current_model", None), "periodic_display", None) is not None:
                self.apply_render_settings(reset_camera=False)
                return
            self._style_current_surface_mesh_actors()

        def _set_surface_mesh_edge_buttons_state(self, checked: bool) -> None:
            """Sync every preview mesh-line toggle button."""
            for button in getattr(self, "surface_mesh_edge_buttons", []) or []:
                button.blockSignals(True)
                button.setChecked(bool(checked))
                button.blockSignals(False)

        def _style_current_surface_mesh_actors(self) -> None:
            actors = [getattr(self, "current_mesh_actor", None)]
            actors.extend(getattr(self, "current_region_mesh_actors", []) or [])
            for actor in actors:
                if actor is not None:
                    self._style_main_mesh_actor(actor)
            self._render_preview_without_camera_reset()

        def _render_preview_without_camera_reset(self) -> None:
            try:
                request_plotter_render(self.plotter)
                self._refresh_embedded_preview()
            except Exception:
                logger.warning('Failed to render camera update', exc_info=True)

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
                xtitle_italic=RENDER_AXIS_TITLE_ITALIC,
                ytitle_italic=RENDER_AXIS_TITLE_ITALIC,
                ztitle_italic=RENDER_AXIS_TITLE_ITALIC,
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

        def _apply_camera_projection_policy(self, view_name: str, bounds: tuple[float, ...]) -> bool:
            cam = self.plotter.renderer.GetActiveCamera()
            cam.ParallelProjectionOn()
            cam.SetParallelScale(self._camera_parallel_scale(bounds, view_name))
            return True

        def _reset_camera_to_bounds(self, bounds: tuple[float, ...]) -> None:
            """Center and fit the active camera to the complete product bounds."""
            try:
                self.plotter.renderer.ResetCamera(*bounds)
            except Exception:
                try:
                    self.plotter.renderer.ResetCamera()
                except Exception:
                    logger.warning('Failed to reset camera after bounds fallback', exc_info=True)

        def set_camera_view(self, view_name: str) -> None:
            self._sync_view_button_states(view_name)
            if self.plotter is None or (
                self.current_mesh is None and self.current_mode != "Topology Optimization" and self._mesh_workbench_grid() is None
            ):
                return
            if self.current_mode == "Topology Optimization" and self.topology_workspace.viewport.mesh is None:
                return
            b = self._camera_bounds()
            center = ((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, (b[4] + b[5]) / 2.0)
            dist = max(b[1] - b[0], b[3] - b[2], b[5] - b[4], 1.0) * 2.8
            cam = self.plotter.renderer.GetActiveCamera()
            cam.SetWindowCenter(0.0, 0.0)
            cam.SetFocalPoint(*center)
            axis_view_name = self._camera_view_alias(view_name)
            custom = self._custom_camera_vectors(view_name)
            if custom is not None:
                normal, up = custom
                position = np.asarray(center, dtype=float) + self._unit_vector(normal) * dist
                cam.SetPosition(float(position[0]), float(position[1]), float(position[2]))
                cam.SetViewUp(*self._unit_vector(up))
            elif axis_view_name == "Y":
                cam.SetPosition(center[0], center[1] + dist, center[2])
                cam.SetViewUp(0, 0, 1)
            elif axis_view_name == "Y'":
                cam.SetPosition(center[0], center[1] - dist, center[2])
                cam.SetViewUp(0, 0, 1)
            elif axis_view_name == "Z":
                cam.SetPosition(center[0], center[1], center[2] + dist)
                cam.SetViewUp(0, -1, 0)
            elif axis_view_name == "Z'":
                cam.SetPosition(center[0], center[1], center[2] - dist)
                cam.SetViewUp(0, 1, 0)
            elif axis_view_name == "X":
                cam.SetPosition(center[0] + dist, center[1], center[2])
                cam.SetViewUp(0, 0, 1)
            elif axis_view_name == "X'":
                cam.SetPosition(center[0] - dist, center[1], center[2])
                cam.SetViewUp(0, 0, 1)
            else:
                direction, up = camera_vectors(
                    view_name, getattr(self, "custom_camera_views", None),
                )
                cam.SetPosition(*(center[index] + dist * direction[index] for index in range(3)))
                cam.SetViewUp(*self._unit_vector(up))
            is_orthographic_view = self._apply_camera_projection_policy(view_name, b)
            self._reset_camera_to_bounds(b)
            if is_orthographic_view and view_name != ORTHO_CAMERA_VIEW:
                self._apply_camera_projection_policy(view_name, b)
            try:
                if not is_orthographic_view:
                    cam.Zoom(0.88)
            except Exception:
                logger.warning('Failed to zoom camera', exc_info=True)
            try:
                self.plotter.renderer.ResetCameraClippingRange(*b)
            except Exception:
                try:
                    self.plotter.renderer.ResetCameraClippingRange()
                except Exception:
                    logger.warning('Failed to reset camera clipping after bounds fallback', exc_info=True)
            request_plotter_render(self.plotter)
            self._refresh_embedded_preview()

        @display_step("scene_clear_seconds")
        def _clear_render_scene(self) -> None:
            surface_controller = getattr(self, "surface_interaction_controller", None)
            if surface_controller is not None:
                surface_controller.clear_targets(render=False)
            self.selected_surface_reference = None
            self.selected_surface_mesh = None
            self.selected_surface_actor = None
            clear_section_planes = getattr(self, "_clear_section_clipping_planes", None)
            if callable(clear_section_planes):
                clear_section_planes()
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            for actor_name in (
                "current_scalar_actor",
                "current_scalarbar_actor",
                "current_mesh_actor",
                "current_axes_actor",
                "current_section_volume_edges_actor",
                "current_section_cap_actor",
            ):
                actor = getattr(self, actor_name, None)
                if renderer is not None and actor is not None:
                    try:
                        renderer.RemoveActor(actor)
                    except Exception:
                        logger.debug('Scene actor cleanup failed', exc_info=True)
                    try:
                        renderer.RemoveActor2D(actor)
                    except Exception:
                        logger.debug('Scene 2D actor cleanup failed', exc_info=True)
                setattr(self, actor_name, None)
            if renderer is not None:
                for actor in list(getattr(self, "current_region_mesh_actors", []) or []):
                    try:
                        renderer.RemoveActor(actor)
                    except Exception:
                        logger.debug('Region actor cleanup failed', exc_info=True)
                try:
                    renderer.RemoveAllViewProps()
                except Exception:
                    logger.debug('Scene props cleanup failed', exc_info=True)
            try:
                self.plotter.clear()
            except Exception:
                logger.debug('Plotter cleanup failed', exc_info=True)
            self._show_origin_reference()
            self.current_vedo_mesh = None
            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            self.current_scalar_actor = None
            self.current_scalarbar_actor = None
            self.current_section_volume_edges_actor = None
            self._rendered_display_mesh_id = None
            self._surface_actor_base_opacities = {}

        def _show_origin_reference(self, bounds: tuple[float, ...] | None = None) -> None:
            scene = getattr(self, "origin_reference_scene", None)
            if scene is not None:
                scene.show(bounds)

        def _hide_origin_reference(self) -> None:
            scene = getattr(self, "origin_reference_scene", None)
            if scene is not None:
                scene.hide()

        def _sync_surface_interaction_targets(self) -> None:
            controller = getattr(self, "surface_interaction_controller", None)
            if controller is None:
                return
            if self.current_mode == MESH_MODE:
                controller.set_enabled(False, render=False)
                return
            actors = [getattr(self, "current_mesh_actor", None)]
            actors.extend(getattr(self, "current_region_mesh_actors", []) or [])
            controller.set_enabled(self._surface_interaction_enabled(), render=False)
            controller.set_targets_async(
                [actor for actor in actors if actor is not None], self.submit_background,
            )

        def _surface_interaction_enabled(self) -> bool:
            if self.current_mode in ("Topology Optimization", MESH_MODE):
                return False
            from services.multiple_design_constants import MULTIPLE_MODE
            from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES

            mode = getattr(self, "current_mode", None)
            button = getattr(self, "surface_select_button", None)
            requested = button is not None and button.isChecked()
            return requested and mode != MULTIPLE_MODE and mode not in TEXTURE_WORKSPACE_MODES

        def _on_surface_selection_button_toggled(self, checked: bool) -> None:
            if getattr(getattr(self, "current_model", None), "periodic_display", None) is not None:
                self.apply_render_settings(reset_camera=False)
            controller = getattr(self, "surface_interaction_controller", None)
            enabled = bool(checked) and self._surface_interaction_enabled()
            if controller is not None:
                controller.set_enabled(enabled)
            message = SURFACE_SELECT_MODE_STATUS if enabled else SURFACE_SELECT_MODE_CLOSED_STATUS
            self.status.setText(message)

        def _on_viewport_surface_changed(self, hit) -> None:
            if hit is None:
                self._publish_surface_reference(None, None, None)
                return
            result = mesh_surface_reference(hit.target.mesh, hit.cell_id, hit.point)
            if not result.is_success or result.value is None:
                self.status.setText(result.error or SURFACE_SELECTION_ERROR_STATUS)
                return
            reference = surface_reference_toward_view(result.value, self._surface_view_position())
            self._publish_surface_reference(reference, hit.target.mesh, hit.target.actor)
            self.status.setText(SURFACE_SELECTED_STATUS)

        def _surface_view_position(self) -> tuple[float, float, float]:
            camera = self.plotter.renderer.GetActiveCamera()
            return tuple(float(value) for value in camera.GetPosition())

        def _publish_surface_reference(self, reference, mesh, actor) -> None:
            self.selected_surface_reference = reference
            self.selected_surface_mesh = mesh
            self.selected_surface_actor = actor
            workbench = getattr(self, "feature_workbench", None)
            callback = getattr(workbench, "on_viewport_surface_changed", None)
            if callable(callback):
                callback(reference, mesh, actor)

        def _try_update_existing_actor(self, display_mesh, render_color: str, reset_camera: bool) -> bool:
            if reset_camera or display_mesh is None:
                return False
            if getattr(self, "current_vedo_mesh", None) is None or getattr(self, "current_mesh_actor", None) is None:
                return False
            if getattr(self, "_rendered_display_mesh_id", None) != id(display_mesh):
                return False
            if self._scalar_overlay_enabled():
                return False
            if getattr(self, "designer_render_enabled", False) or getattr(self, "section_enabled", False):
                return False
            if getattr(self, "current_region_vedo_meshes", None) or getattr(self, "current_region_mesh_actors", None):
                return False
            if isinstance(getattr(getattr(self, "current_model", None), "wall_layer_parts", None), dict):
                return False
            overlay_provider = getattr(self, "_region_overlay_for_display", None)
            overlay = overlay_provider() if callable(overlay_provider) else None
            if isinstance(overlay, dict) and overlay.get("regions"):
                return False
            try:
                if not (
                    self._apply_texture_brick_colors(self.current_vedo_mesh, display_mesh, render_color)
                    or self._apply_fdm_layer_colors(self.current_vedo_mesh, display_mesh, render_color)
                ):
                    self.current_vedo_mesh.c(render_color)
                self._style_main_mesh_actor(self.current_mesh_actor)
                request_plotter_render(self.plotter)
                self._refresh_embedded_preview()
                return True
            except Exception:
                return False

        def _try_update_scalar_overlay(self) -> bool:
            display_mesh = self._mesh_for_display()
            if not self._scalar_actor_update_available(display_mesh):
                return False
            try:
                if not self._scalar_overlay_enabled():
                    return self._clear_scalar_actor_colors()
                if self._schedule_scalar_array_preparation():
                    return True
                if self._chunked_scalar_actor_update_available():
                    return self._apply_chunked_scalar_actor_values()
                values, vmin, vmax = self._cached_gradient_values_for_vertices(display_mesh)
                return self._apply_scalar_actor_values(values, vmin, vmax)
            except Exception:
                return False

        def _scalar_actor_update_available(self, display_mesh) -> bool:
            if self._chunked_scalar_actor_update_available():
                return True
            if display_mesh is None or getattr(self, "current_mesh_actor", None) is None:
                return False
            if getattr(self, "_rendered_display_mesh_id", None) != id(display_mesh):
                return False
            if getattr(self, "designer_render_enabled", False):
                return False
            return not self._scalar_actor_has_complex_colors()

        def _chunked_scalar_actor_update_available(self) -> bool:
            parts = tuple(getattr(self, "current_mesh_parts", ()) or ())
            actors = tuple(getattr(self, "current_region_mesh_actors", ()) or ())
            model = getattr(self, "current_model", None)
            return bool(parts and getattr(model, "mesh_chunks", ()) and len(parts) == len(actors))

        def _scalar_actor_has_complex_colors(self) -> bool:
            if getattr(self, "current_region_mesh_actors", None):
                return True
            if self._region_overlay_for_display() is not None:
                return True
            if self._sequential_overlay_for_display() is not None:
                return True
            layers = getattr(getattr(self, "current_model", None), "wall_layer_parts", None)
            return isinstance(layers, dict) and bool(layers)

        def _apply_scalar_actor_values(self, values, vmin: float, vmax: float) -> bool:
            mapper = self.current_mesh_actor.GetMapper()
            if not self._apply_scalar_values_to_mapper(mapper, values, vmin, vmax):
                return False
            self.current_scalar_actor = self.current_mesh_actor
            self._replace_scalar_bar(mapper.GetLookupTable(), vmin, vmax)
            return self._render_scalar_actor()

        def _apply_chunked_scalar_actor_values(self) -> bool:
            cached = getattr(self, "_scalar_overlay_batch_cached_value", None)
            if cached is None:
                return False
            values_by_mesh, vmin, vmax = cached
            actors = tuple(self.current_region_mesh_actors)
            if len(values_by_mesh) != len(actors):
                return False
            for actor, values in zip(actors, values_by_mesh):
                if not self._apply_scalar_values_to_mapper(actor.GetMapper(), values, vmin, vmax):
                    return False
            self.current_scalar_actor = actors[0]
            self._replace_scalar_bar(actors[0].GetMapper().GetLookupTable(), vmin, vmax)
            return self._render_scalar_actors(actors)

        def _apply_scalar_values_to_mapper(self, mapper, values, vmin: float, vmax: float) -> bool:
            mesh = mapper.GetInput()
            if mesh is None or mesh.GetNumberOfPoints() != len(values):
                return False
            mesh.GetPointData().SetScalars(self._render_scalar_array(values, vmin, vmax))
            self._configure_scalar_mapper(mapper, vmin, vmax)
            return True

        @staticmethod
        def _vtk_scalar_array(values, vmin: float, vmax: float):
            numpy_to_vtk = getattr(importlib.import_module("vtk.util.numpy_support"), "numpy_to_vtk")
            clean = np.nan_to_num(values, nan=vmin, posinf=vmax, neginf=vmin)
            scalar_array = numpy_to_vtk(np.ascontiguousarray(clean, dtype=np.float32), deep=True)
            scalar_array.SetName(SCALAR_ARRAY_NAME)
            return scalar_array

        def _configure_scalar_mapper(self, mapper, vmin: float, vmax: float) -> None:
            mapper.ScalarVisibilityOn()
            mapper.SetLookupTable(self._vtk_lookup_table(self._active_scalar_cmap(), vmin, vmax))
            mapper.SetScalarRange(float(vmin), float(vmax))
            mapper.SetColorModeToMapScalars()
            mapper.SetScalarModeToUsePointData()
            mapper.Modified()

        def _replace_scalar_bar(self, lookup_table, vmin: float, vmax: float) -> None:
            self._remove_scalar_bar()
            self.current_scalarbar_actor = self._add_vtk_scalarbar(lookup_table, vmin, vmax)

        def _remove_scalar_bar(self) -> None:
            actor = getattr(self, "current_scalarbar_actor", None)
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            if actor is not None and renderer is not None:
                renderer.RemoveActor2D(actor)
            self.current_scalarbar_actor = None

        def _clear_scalar_actor_colors(self) -> bool:
            actors = tuple(getattr(self, "current_region_mesh_actors", ()) or ())
            if not self._chunked_scalar_actor_update_available():
                actors = (self.current_mesh_actor,)
            for actor in actors:
                actor.GetMapper().ScalarVisibilityOff()
                actor.GetMapper().Modified()
            self._remove_scalar_bar()
            self.current_scalar_actor = None
            meshes = tuple(getattr(self, "current_region_vedo_meshes", ()) or ())
            render_color = self._current_material_render_color()
            for mesh in meshes or (getattr(self, "current_vedo_mesh", None),):
                if mesh is not None and not self._apply_fdm_layer_colors(mesh, self._mesh_for_display(), render_color):
                    mesh.c(render_color)
            return self._render_scalar_actors(actors)

        def _render_scalar_actor(self) -> bool:
            return self._render_scalar_actors((self.current_mesh_actor,))

        def _render_scalar_actors(self, actors) -> bool:
            for actor in actors:
                self._style_main_mesh_actor(actor)
            request_plotter_render(self.plotter)
            self._refresh_embedded_preview()
            return True

        def _ensure_render_viewport(self: "RenderViewportHost") -> None:
            if getattr(self, "plotter", None) is not None:
                return
            initializer = getattr(self, "_initialize_preview_viewport", None)
            if callable(initializer):
                initializer()
            if getattr(self, "plotter", None) is None:
                raise RuntimeError("3D preview viewport is unavailable.")

        @display_step("scene_and_render_seconds")
        def apply_render_settings(self, reset_camera: bool) -> None:
            if not (getattr(self, "_region_render_committing", False)
                    or getattr(self, "_scalar_arrays_committing", False)):
                cancel = getattr(self, "cancel_background_key", None)
                if cancel is not None:
                    cancel("render-settings")
            if self.current_mode == "Topology Optimization" and hasattr(self, "topology_workspace"):
                self.topology_workspace.viewport.show(reset_camera=reset_camera)
                return
            if self._render_mesh_workbench_result(reset_camera):
                return
            if self.current_mesh is None:
                return
            self._ensure_render_viewport()
            render_color = self._current_material_render_color()
            self._sync_material_color_controls(render_color)
            self.preview_hint.hide()

            from services.periodic_display_policy import periodic_render_allowed, periodic_display_for_model
            periodic = periodic_display_for_model(self.current_model)
            if periodic is not None and periodic_render_allowed(self):
                self._render_periodic_display(periodic, render_color, reset_camera)
                return
            if getattr(self, "_periodic_bounds_only", False):
                self._build_pyvista_mesh(self.current_model, allow_periodic=False)

            beam_geometry = getattr(self.current_model, "beam_lattice_geometry", None)
            beam_geometry = beam_geometry or getattr(self.current_model, "beam_preview_geometry", None)
            if beam_geometry is not None:
                self._render_beam_preview_geometry(beam_geometry, render_color, reset_camera)
                return

            if self._scalar_overlay_enabled() and self._schedule_scalar_array_preparation(reset_camera):
                return
            if self._chunked_scalar_render_required():
                self._render_mesh_chunks(render_color, reset_camera)
                if not self._try_update_scalar_overlay():
                    self.status.setText("Scalar view could not be applied to mesh chunks.")
                return
            if self._chunked_render_allowed():
                self._render_mesh_chunks(render_color, reset_camera)
                return
            if self._materialize_chunks_for_advanced_render(reset_camera):
                return
            display_mesh = self._mesh_for_display()
            if self._schedule_region_render_preparation(display_mesh, reset_camera):
                return
            if self._try_update_existing_actor(display_mesh, render_color, reset_camera):
                return

            self._prepare_surface_scene()

            if display_mesh is None or display_mesh.n_points == 0:
                request_plotter_render(self.plotter)
                self._refresh_embedded_preview()
                return

            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            solid_display = self._solid_volume_for_display()
            if solid_display is not None:
                self._add_solid_volume_actor(solid_display, render_color)
                self._sync_solid_volume_section()
                self.current_axes_actor = None
                self._finish_render_view(reset_camera, tuple(float(v) for v in solid_display.bounds))
                return
            scalar_overlay_enabled = self._scalar_overlay_enabled() and not self._physical_core_material_overlay_active()
            if scalar_overlay_enabled:
                if self._add_scalar_actor_direct(display_mesh):
                    self.current_vedo_mesh = None
                    self.current_axes_actor = None
                    self._apply_fast_section_plane(render=False)
                    self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))
                    return
                self.gradient_enabled = False
                self.csa_enabled = False
                self.field_view_enabled = False
                for button_name in ("gradient_button", "csa_button", "field_view_button"):
                    button = getattr(self, button_name, None)
                    if button is not None:
                        button.blockSignals(True)
                        button.setChecked(False)
                        button.blockSignals(False)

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

            self.current_vedo_mesh = create_render_mesh(display_mesh, render_color)
            if self._apply_texture_brick_colors(self.current_vedo_mesh, display_mesh, render_color):
                pass
            elif self._apply_fdm_layer_colors(self.current_vedo_mesh, display_mesh, render_color):
                pass
            elif self._apply_region_cell_colors(self.current_vedo_mesh):
                pass
            elif self._apply_sequential_structure_cell_colors(self.current_vedo_mesh, display_mesh):
                pass
            try:
                self._style_main_mesh_actor(self.current_vedo_mesh.actor)
            except Exception:
                logger.warning('Failed to style main mesh actor', exc_info=True)
            self.plotter.add(self.current_vedo_mesh)
            self.current_mesh_actor = self.current_vedo_mesh.actor
            self._rendered_display_mesh_id = id(display_mesh)
            self.current_axes_actor = None
            self._add_designer_axes_if_enabled()
            self._apply_fast_section_plane(render=False)
            self._add_merge_region_overlay()

            self._finish_render_view(reset_camera, tuple(float(v) for v in display_mesh.bounds))

            self._sync_texture_selection_target()

        def _render_scalar_array(self, values, vmin, vmax):
            prepared = getattr(self, "_prepared_scalar_arrays", {})
            array = prepared.get(id(values))
            return array if array is not None else self._vtk_scalar_array(values, vmin, vmax)

        def _schedule_scalar_array_preparation(self, reset_camera=None):
            cached = getattr(self, "_scalar_overlay_batch_cached_value", None)
            submit = getattr(self, "submit_background", None)
            if cached is None or submit is None or getattr(self, "_scalar_arrays_committing", False):
                return False
            values, vmin, vmax = cached
            model, mesh = self.current_model, self.current_mesh
            build = self._vtk_scalar_array

            def prepare():
                return {id(value): build(value, vmin, vmax) for value in values}

            def commit(arrays):
                from PySide6.QtCore import QCoreApplication, QThread
                if QThread.currentThread() != QCoreApplication.instance().thread():
                    raise RuntimeError("Scalar commit belongs to the GUI thread.")
                if self.current_model is not model or self.current_mesh is not mesh:
                    return
                self._prepared_scalar_arrays = arrays
                self._scalar_arrays_committing = True
                try:
                    if reset_camera is None and self._try_update_scalar_overlay():
                        return
                    self.apply_render_settings(bool(reset_camera))
                finally:
                    self._scalar_arrays_committing = False
                    self._prepared_scalar_arrays = {}

            submit("render-settings", prepare, commit, status="Preparing scalar arrays...")
            return True

        def _schedule_region_render_preparation(self, display_mesh, reset_camera):
            """Prepare surfaces and colors while retaining the displayed scene."""
            from copy import deepcopy
            from services.render_preparation import prepare_region_surfaces, prepare_wall_layer_surfaces
            from ui_components.render_color_preparation import prepare_cell_colors

            overlay = self._region_overlay_for_display()
            sequential = self._sequential_overlay_for_display()
            layers = getattr(self.current_model, "wall_layer_parts", {})
            if (overlay is None and sequential is None and not layers) or self._scalar_overlay_enabled():
                return False
            if getattr(self, "_region_render_committing", False):
                return False
            regions = deepcopy(overlay.get("regions", [])) if overlay is not None else []
            split = bool(getattr(self, "designer_render_enabled", False)) or any(
                self._region_invisibility(region) > 0 for region in regions
            )
            source = display_mesh.copy(deep=False)
            overlay, sequential = deepcopy(overlay), deepcopy(sequential)
            highlight = (getattr(self, "multiple_selection_highlight_enabled", True),
                         getattr(self, "multiple_selected_index", 0))

            def prepare():
                owned = source.copy(deep=True)
                parts = prepare_region_surfaces(owned, regions) if split and regions else None
                colors = prepare_cell_colors(owned, overlay, sequential, highlight)
                prepared_layers = prepare_wall_layer_surfaces(layers) if layers else {}
                return parts, colors, prepared_layers

            def commit(result):
                from PySide6.QtCore import QCoreApplication, QThread
                if QThread.currentThread() != QCoreApplication.instance().thread():
                    raise RuntimeError("Render commit belongs to the GUI thread.")
                if self.current_mesh is not display_mesh:
                    return
                self._prepared_region_parts, self._prepared_cell_colors, self._prepared_wall_layers = result
                self._region_render_committing = True
                try:
                    self.apply_render_settings(reset_camera)
                finally:
                    self._region_render_committing = False
                    self._prepared_region_parts = self._prepared_cell_colors = None
                    self._prepared_wall_layers = None

            self.submit_background("render-settings", prepare, commit, status="Preparing render geometry...")
            return True

        def _render_periodic_display(self, display, render_color, reset_camera):
            from ui_components.periodic_display_renderer import create_periodic_actors

            self._prepare_chunked_scene()
            actors = create_periodic_actors(display, render_color, self._style_main_mesh_actor)
            for actor in actors:
                self.plotter.renderer.AddActor(actor)
            self.current_mesh_actor = actors[0]
            self.current_region_mesh_actors = actors
            self.current_vedo_mesh = None
            self.current_axes_actor = None
            self._rendered_display_mesh_id = id(display)
            self._finish_render_view(reset_camera, display.bounds)

        def _render_beam_preview_geometry(self, geometry, render_color: str, reset_camera: bool) -> None:
            from ui_components.beam_preview_renderer import create_beam_preview_actors

            self._prepare_chunked_scene()
            actors = create_beam_preview_actors(geometry, render_color)
            for actor in actors:
                self._style_main_mesh_actor(actor)
                self.plotter.renderer.AddActor(actor)
            self.current_mesh_actor = actors[0]
            self.current_region_mesh_actors = list(actors)
            self.current_vedo_mesh = None
            self.current_axes_actor = None
            self._rendered_display_mesh_id = id(geometry)
            self._finish_render_view(reset_camera, geometry.bounds)

        def _chunked_render_allowed(self) -> bool:
            parts = getattr(self, "current_mesh_parts", ())
            model = getattr(self, "current_model", None)
            if not parts or not getattr(model, "mesh_chunks", ()):
                return False
            return not (
                self._scalar_overlay_enabled()
                or getattr(self, "designer_render_enabled", False)
                or self._solid_volume_for_display() is not None
            )

        def _chunked_scalar_render_required(self) -> bool:
            parts = getattr(self, "current_mesh_parts", ())
            model = getattr(self, "current_model", None)
            # Physical Core Layers keep material colors; same guard as the non-chunked path.
            return bool(
                parts
                and getattr(model, "mesh_chunks", ())
                and self._scalar_overlay_enabled()
                and not self._physical_core_material_overlay_active()
            )

        def _materialize_chunks_for_advanced_render(self, reset_camera=False) -> bool:
            from copy import copy
            from services.render_preparation import prepare_materialized_mesh

            model = getattr(self, "current_model", None)
            if not getattr(model, "mesh_chunks", ()):
                return False
            snapshot = copy(model)

            def commit(result):
                if self.current_model is not model:
                    return
                vertices, faces, mesh = result
                model.vertices, model.faces, model.mesh_chunks = vertices, faces, ()
                self.current_mesh = mesh
                self.current_mesh_parts = [mesh]
                self.current_solid_mesh = getattr(model, "volume_mesh", None)
                self.apply_render_settings(reset_camera)

            self.submit_background(
                "render-settings", lambda: prepare_materialized_mesh(snapshot), commit,
                status="Preparing render geometry...",
            )
            return True

        def _render_mesh_chunks(self, render_color: str, reset_camera: bool) -> None:
            from ui_components.render_color_preparation import prepare_chunk_cell_colors

            self._prepare_chunked_scene()
            meshes = [create_render_mesh(part, render_color) for part in self.current_mesh_parts]
            offset=0
            bounds=self._chunked_bounds()
            highlight=(getattr(self,"multiple_selection_highlight_enabled",True),
                       getattr(self,"multiple_selected_index",0))
            for mesh,part in zip(meshes,self.current_mesh_parts):
                if not self._scalar_overlay_enabled():
                    colors=prepare_chunk_cell_colors(part,self.current_model,offset,bounds,highlight)
                    if colors is not None:
                        self._set_direct_cell_rgba_colors(mesh,colors)
                offset+=part.n_cells
                self._style_main_mesh_actor(mesh.actor)
                self._mark_actor_geometry_static(mesh.actor)
                self.plotter.add(mesh)
            self.current_region_vedo_meshes = meshes
            self.current_region_mesh_actors = [mesh.actor for mesh in meshes]
            self.current_vedo_mesh = meshes[0]
            self.current_mesh_actor = meshes[0].actor
            self.current_axes_actor = None
            self._apply_fast_section_plane(render=False)
            self._finish_render_view(reset_camera, self._chunked_bounds())

        @staticmethod
        def _mark_actor_geometry_static(actor) -> None:
            mapper = actor.GetMapper()
            static_on = getattr(mapper, "StaticOn", None)
            if callable(static_on):
                static_on()

        def _prepare_chunked_scene(self) -> None:
            self._prepare_surface_scene()

        def _prepare_surface_scene(self) -> None:
            """Share the normal model's light rig across mesh and glyph actors."""
            self._clear_render_scene()
            self.plotter.renderer.RemoveAllLights()
            restore_main_renderer_defaults(self.plotter.renderer)
            if getattr(self, "designer_render_enabled", False):
                try:
                    self._configure_preview_lights()
                except Exception:
                    logger.warning('Failed to configure preview lights', exc_info=True)

        def _chunked_bounds(self) -> tuple[float, ...]:
            bounds = np.asarray([part.bounds for part in self.current_mesh_parts], dtype=float)
            return (
                float(np.min(bounds[:, 0])), float(np.max(bounds[:, 1])),
                float(np.min(bounds[:, 2])), float(np.max(bounds[:, 3])),
                float(np.min(bounds[:, 4])), float(np.max(bounds[:, 5])),
            )

        def _apply_texture_brick_colors(self, actor_mesh, display_mesh, base_color: str) -> bool:
            """Apply the selected relief color when brick cell metadata exists."""
            from ui_components.texture_brick_cell_colors import apply_texture_brick_cell_colors

            color_getter = getattr(self, "_advanced_brick_color", None)
            if not callable(color_getter):
                return False
            return apply_texture_brick_cell_colors(actor_mesh, display_mesh, base_color, color_getter())

        def _apply_fdm_layer_colors(self, actor_mesh, display_mesh, base_color: str) -> bool:
            """Show the layer boundaries on flush walls using the material's color."""
            profile = getattr(getattr(self, "current_model", None), "profile", None) or {}
            metrics = profile.get("fdm_layer_metrics", {})
            if "z_min" not in metrics or display_mesh is None or not display_mesh.is_all_triangles:
                return False
            import pyvista as pv

            points = np.asarray(display_mesh.points, dtype=np.float64)
            faces = np.asarray(display_mesh.regular_faces)
            z = (points[faces, 2] - metrics["z_min"]) / metrics["layer_thickness"]
            height = z.mean(axis=1)
            # Assign flat upward faces on a layer boundary to the layer beneath.
            flat = np.flatnonzero(np.ptp(z, axis=1) < 1e-6)
            xy = points[faces[flat], :2]
            first = xy[:, 1] - xy[:, 0]
            second = xy[:, 2] - xy[:, 0]
            upward = first[:, 0] * second[:, 1] > first[:, 1] * second[:, 0]
            height[flat[upward]] -= 1e-6
            stripes = np.maximum(0, np.floor(height)).astype(np.int32) % 2
            color = np.asarray(pv.Color(base_color).float_rgb)
            shade = color * 0.84 if color.max() > 0.35 else color * 0.84 + 0.16
            actor_mesh.cmap([tuple(color), tuple(shade)], stripes, on="cells", vmin=0, vmax=1, n_colors=2)
            return True

        def _sync_texture_selection_target(self) -> None:
            """Bind Texture Studio picking to the current editable mesh actor."""
            from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES

            controller = getattr(self, "selection_controller", None)
            if getattr(self, "current_mode", None) not in TEXTURE_WORKSPACE_MODES or controller is None:
                return
            controller.bind_viewport(self.plotter, getattr(self, "preview_interactor", None))
            controller.set_mesh(
                self.current_mesh,
                preserve_selection=bool(getattr(self, "_texture_preview_rendering", False)),
            )
            controller.set_pick_actor(self.current_mesh_actor)
            controller.update_selection_visual()

        def _solid_volume_for_display(self, solid=None):
            if solid is None:
                solid = getattr(self, "current_solid_mesh", None)
            if solid is None or int(getattr(solid, "n_cells", 0) or 0) <= 0:
                return None
            if not getattr(self, "section_enabled", False):
                return solid
            plane = self._section_plane_definition()
            if plane is None:
                return solid
            normal, origin = plane
            return solid.clip(normal=normal, origin=origin, invert=False)

        def _mesh_workbench_grid(self):
            if getattr(self, "current_mode", None) != MESH_MODE:
                return None
            result = getattr(getattr(self, "mesh_workbench", None), "result", None)
            return result.preview if result is not None else None

        def _render_mesh_workbench_result(self, reset_camera: bool) -> bool:
            grid = self._mesh_workbench_grid()
            if grid is None:
                return False
            self._ensure_render_viewport()
            self.preview_hint.hide()
            self._prepare_surface_scene()
            display = self._solid_volume_for_display(grid)
            self._add_solid_volume_actor(display, self._current_material_render_color(), workbench=True)
            self._mesh_workbench_preview_visible = True
            self._finish_render_view(reset_camera, tuple(float(value) for value in grid.bounds))
            return True

        def _add_solid_volume_actor(self, solid, render_color: str, *, workbench=False) -> None:
            import pyvista as pv
            import vtk

            mapper = vtk.vtkDataSetMapper()
            mapper.SetInputData(solid)
            mapper.ScalarVisibilityOff()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            color = render_color if workbench else self._solid_volume_render_color(render_color)
            actor.GetProperty().SetColor(*pv.Color(color).float_rgb)
            self._style_main_mesh_actor(actor)
            self.plotter.renderer.AddActor(actor)
            self.current_mesh_actor = actor
            self.current_vedo_mesh = None
            self._rendered_display_mesh_id = id(solid)

        def _solid_volume_render_color(self, render_color: str) -> str:
            """Use warning red once per generated volume, then honor user color."""
            source_id = id(getattr(self, "current_solid_mesh", None))
            if getattr(self, "_solid_volume_color_mesh_id", None) == source_id:
                return render_color
            self._solid_volume_color_mesh_id = source_id
            self.current_color = TETRA_VOLUME_DEFAULT_COLOR
            self._sync_material_color_controls(TETRA_VOLUME_DEFAULT_COLOR)
            return TETRA_VOLUME_DEFAULT_COLOR

        def _sync_solid_volume_section(self) -> None:
            self._clear_volume_section_edges_actor()
            if not getattr(self, "section_enabled", False):
                return
            plane = self._section_plane_definition()
            if plane is None:
                return
            normal, origin = plane
            self._sync_volume_section_edges_actor(normal, origin)
            self._request_section_area(normal, origin, render=False)

        def _clear_volume_section_edges_actor(self) -> None:
            actor = getattr(self, "current_section_volume_edges_actor", None)
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            if actor is not None and renderer is not None:
                renderer.RemoveActor(actor)
            self.current_section_volume_edges_actor = None

        def _sync_volume_section_edges_actor(self, normal, origin) -> None:
            from services.tetrahedral_section_mesh import tetrahedral_section_edges

            result = tetrahedral_section_edges(self.current_solid_mesh, normal, origin)
            if not result.is_success or result.value is None:
                return
            self._add_volume_section_edges_actor(result.value)

        def _add_volume_section_edges_actor(self, edges) -> None:
            import pyvista as pv
            import vtk

            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(edges)
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            self._style_volume_section_edges(actor, pv)
            self.plotter.renderer.AddActor(actor)
            self.current_section_volume_edges_actor = actor

        @staticmethod
        def _style_volume_section_edges(actor, pyvista) -> None:
            prop = actor.GetProperty()
            prop.SetColor(*pyvista.Color(TETRA_SECTION_EDGE_COLOR).float_rgb)
            prop.SetLineWidth(TETRA_SECTION_EDGE_LINE_WIDTH)
            prop.SetOpacity(TETRA_SECTION_EDGE_OPACITY)
            prop.LightingOff()

        def _style_main_mesh_actor(self, actor, base_opacity: float | None = None) -> None:
            prop = actor.GetProperty()
            prop.SetOpacity(self._actor_material_opacity_ratio(actor, base_opacity))
            self._show_surface_mesh_edges(prop)
            if getattr(self, "designer_render_enabled", False):
                try:
                    prop.SetInterpolationToPBR()
                    prop.SetRoughness(0.58)
                    prop.SetMetallic(0.03)
                except Exception:
                    logger.debug('PBR material is unavailable', exc_info=True)
                return
            prop.SetInterpolationToFlat()
            lighting = main_material_lighting(getattr(self, "current_lighting", None))
            prop.SetAmbient(lighting.ambient)
            prop.SetDiffuse(lighting.diffuse)
            prop.SetSpecular(lighting.specular)
            prop.SetSpecularPower(lighting.specular_power)

        def _show_surface_mesh_edges(self, prop) -> None:
            try:
                if not getattr(self, "surface_mesh_edges_enabled", False):
                    prop.EdgeVisibilityOff()
                    return
                import pyvista as pv

                prop.EdgeVisibilityOn()
                prop.SetEdgeColor(*self._surface_mesh_edge_render_color(pv))
                prop.SetEdgeOpacity(self._surface_mesh_edge_opacity_ratio())
                prop.SetLineWidth(float(SURFACE_MESH_EDGE_LINE_WIDTH))
            except Exception:
                logger.warning('Failed to apply surface mesh edges', exc_info=True)

        def _surface_mesh_edge_render_color(self, pv) -> tuple[float, float, float]:
            return pv.Color(str(getattr(self, "surface_mesh_edge_color", SURFACE_MESH_EDGE_COLOR) or SURFACE_MESH_EDGE_COLOR)).float_rgb

        def _surface_mesh_edge_opacity_ratio(self) -> float:
            value = float(getattr(self, "surface_mesh_edge_opacity", SURFACE_MESH_EDGE_OPACITY))
            return max(0.0, min(1.0, value / 100.0))

        def _material_opacity_ratio(self) -> float:
            value = float(getattr(self, "material_opacity", MATERIAL_OPACITY_DEFAULT))
            clamped = max(MATERIAL_OPACITY_MIN, min(MATERIAL_OPACITY_MAX, value))
            return clamped / float(MATERIAL_OPACITY_MAX)

        def _actor_material_opacity_ratio(self, actor, base_opacity: float | None = None) -> float:
            opacities = getattr(self, "_surface_actor_base_opacities", {})
            if base_opacity is not None:
                opacities[id(actor)] = max(0.0, min(1.0, float(base_opacity)))
                self._surface_actor_base_opacities = opacities
            return float(opacities.get(id(actor), 1.0)) * self._material_opacity_ratio()

        def _add_wall_layer_actor_meshes(self) -> bool:
            model = getattr(self, "current_model", None)
            parts = getattr(model, "wall_layer_parts", None)
            if not isinstance(parts, dict) or not parts:
                return False
            if self._physical_core_material_overlay_active():
                return False
            if self._scalar_overlay_enabled():
                return False
            try:
                import pyvista as pv

                colors = {"outer": "#3A6DB5", "core": "#C98035"}
                any_added = False
                for key in ("outer", "core"):
                    part = parts.get(key)
                    if not part:
                        continue
                    prepared = getattr(self, "_prepared_wall_layers", None)
                    if prepared is not None:
                        mesh_data = prepared.get(key)
                        if mesh_data is None:
                            continue
                    else:
                        vertices = np.asarray(part.get("vertices"), dtype=float)
                        faces = np.asarray(part.get("faces"), dtype=np.int32)
                        if vertices.size == 0 or faces.size == 0:
                            continue
                        padding = np.full((len(faces), 1), 3)
                        mesh_data = pv.PolyData(vertices, np.hstack([padding, faces]).flatten())
                    layer_mesh = create_render_mesh(mesh_data, colors.get(key, "#6E8F5B"))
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
                    logger.debug('Failed region render cleanup failed', exc_info=True)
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
                        logger.warning('Failed to clear mesh scalar data after fallback', exc_info=True)
                scalar_array = self._render_scalar_array(scalar_values, vmin, vmax)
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
                self.current_scalarbar_actor = self._add_vtk_scalarbar(lut, vmin, vmax)
                self._rendered_display_mesh_id = id(display_mesh)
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
                logger.debug('Optional lookup-table styling is unavailable', exc_info=True)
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

        def _add_vtk_scalarbar(self, lut, vmin: float = 0.0, vmax: float = 1.0):
            import vtk

            scalarbar = vtk.vtkScalarBarActor()
            scalarbar.SetLookupTable(lut)
            scalarbar.SetTitle(scalar_bar_title(self))
            scalarbar.SetNumberOfLabels(6)
            scalarbar.SetLabelFormat(self._scalar_bar_label_format(vmin, vmax))
            try:
                scalarbar.SetMaximumNumberOfColors(max(int(lut.GetNumberOfTableValues()), 2))
            except Exception:
                logger.debug('Optional scalar-bar color limit is unavailable', exc_info=True)
            scalarbar.SetMaximumWidthInPixels(85)
            scalarbar.SetMaximumHeightInPixels(260)
            scalarbar.SetPosition(*scalar_bar_position(self))
            scalarbar.SetWidth(0.12)
            scalarbar.SetHeight(0.60)
            try:
                scalarbar.DrawFrameOff()
            except Exception:
                logger.debug('Optional scalar-bar frame setting is unavailable', exc_info=True)
            try:
                scalarbar.UnconstrainedFontSizeOn()
            except Exception:
                logger.debug('Optional scalar-bar font sizing is unavailable', exc_info=True)
            for method_name, value in (
                ("SetBarRatio", 0.34),
                ("SetTitleRatio", 0.12),
                ("SetTextPad", 4),
            ):
                try:
                    getattr(scalarbar, method_name)(value)
                except Exception:
                    logger.debug('Optional scalar-bar layout setting is unavailable', exc_info=True)
            self._apply_scalar_bar_font_style(scalarbar)
            self.plotter.renderer.AddActor2D(scalarbar)
            return scalarbar

        def _scalar_bar_label_format(self: "RenderDisplayHost", vmin: float, vmax: float) -> str:
            precision = int(getattr(self, "scalar_bar_precision", SCALAR_BAR_DEFAULT_PRECISION))
            return scalar_bar_label_format(precision)
