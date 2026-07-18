

import numpy as np

from services.render_subdivision_policy import subdivision_pass_count


from .custom_widgets import (
    _slider_to_azimuth,
    _slider_to_elevation,
    _azimuth_to_slider,
    _elevation_to_slider,
)
from .render_lighting import preview_light_intensities, preview_light_positions
from .render_style_constants import PREVIEW_FILL_LIGHT_COLORS, PREVIEW_KEY_LIGHT_COLOR, PREVIEW_LIGHT_FOCAL_POINT
from ui_components.main_window_state_constants import DEFAULT_LIGHT_AZIMUTH_DEGREES, DEFAULT_LIGHT_ELEVATION_DEGREES
from constants import (
    CSA_PROFILE_AXIS,
    CSA_PROFILE_MIN_RANGE_EPSILON,
    CSA_PROFILE_SAMPLE_COUNT,
    MODEL_COLOR,
    SECTION_CAP_COLOR,
    SECTION_CAP_DUAL_FILL_ALPHA,
    SECTION_CAP_DUAL_FILL_TOLERANCE,
    SECTION_CAP_FIELD_UPSCALE,
    SECTION_CAP_MATERIAL_COLOR,
    SECTION_CAP_MIN_SLICE_POINTS,
    SECTION_CAP_NORMAL_SIGN_EPSILON,
    SECTION_CAP_THICKNESS_RATIO,
    SECTION_POSITION_SCALE,
)
from .render_scalar_mixin import _is_physical_core_overlay, _physical_core_overlay_colors

class RenderSectionMixin:
        def _cached_gradient_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
            cache_key = self._make_scalar_field_cache_key(display_mesh)
            cached_key = getattr(self, "_scalar_field_cached_key", None)
            cached_value = getattr(self, "_scalar_field_cached_value", None)
            if cached_key == cache_key and cached_value is not None:
                return cached_value
            active_mode = self._active_scalar_overlay_mode()
            if active_mode == "csa":
                values = self._csa_values_for_vertices(display_mesh)
            elif active_mode == "field":
                field, _label = self._active_scalar_field("field")
                if field is None and self._region_invisibility_field_available():
                    values = self._region_index_values_for_vertices(display_mesh)
                else:
                    values = self._gradient_values_for_vertices(np.asarray(display_mesh.points, dtype=np.float32))
            else:
                field, _label = self._active_scalar_field("gradient")
                if field is None and self._cad_region_scalar_fallback_available("gradient"):
                    values = self._region_index_values_for_vertices(display_mesh)
                else:
                    values = self._gradient_values_for_vertices(np.asarray(display_mesh.points, dtype=np.float32))
            self._scalar_field_cached_key = cache_key
            self._scalar_field_cached_value = values
            return values

        def _csa_data_available(self) -> bool:
            mesh = getattr(self, "current_mesh", None)
            return bool(mesh is not None and getattr(mesh, "n_points", 0) > 0)

        def _csa_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
            vertices = np.asarray(getattr(display_mesh, "points", []), dtype=np.float32)
            if vertices.size == 0:
                return np.asarray([], dtype=np.float32), 0.0, 1.0
            profile = self._csa_profile_values(display_mesh)
            values = self._interpolate_csa_profile(vertices[:, self._csa_axis_index()], profile)
            return self._bounded_scalar_range(values)

        def _csa_profile_values(self, display_mesh) -> tuple[np.ndarray, np.ndarray]:
            bounds = tuple(float(value) for value in getattr(display_mesh, "bounds", (0, 0, 0, 0, 0, 0)))
            axis_index = self._csa_axis_index()
            start, end = bounds[axis_index * 2], bounds[axis_index * 2 + 1]
            positions = np.linspace(start, end, CSA_PROFILE_SAMPLE_COUNT, dtype=np.float32)
            areas = np.asarray([self._csa_area_at_z(float(value)) for value in positions], dtype=np.float32)
            return positions, areas

        @staticmethod
        def _csa_axis_index() -> int:
            return {"X": 0, "Y": 1, "Z": 2}.get(CSA_PROFILE_AXIS, 2)

        def _csa_area_at_z(self, z_value: float) -> float:
            normal = np.asarray((0.0, 0.0, 1.0), dtype=np.float32)
            origin = self._csa_origin(z_value)
            cap_mesh, area_is_exact = self._section_cap_mesh_with_quality(normal, origin)
            return self._section_cap_area(cap_mesh) if area_is_exact else 0.0

        def _csa_origin(self, z_value: float) -> tuple[float, float, float]:
            bounds = tuple(float(value) for value in getattr(self.current_mesh, "bounds", (0, 0, 0, 0, 0, 0)))
            return ((bounds[0] + bounds[1]) * 0.5, (bounds[2] + bounds[3]) * 0.5, float(z_value))

        def _interpolate_csa_profile(self, z_values: np.ndarray, profile: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
            positions, areas = profile
            if positions.size == 0 or areas.size == 0:
                return np.zeros(len(z_values), dtype=np.float32)
            return np.interp(z_values, positions, areas, left=float(areas[0]), right=float(areas[-1])).astype(np.float32)

        @staticmethod
        def _bounded_scalar_range(values: np.ndarray) -> tuple[np.ndarray, float, float]:
            clean = np.nan_to_num(np.asarray(values, dtype=np.float32), nan=0.0, posinf=0.0, neginf=0.0)
            if clean.size == 0:
                return clean, 0.0, 1.0
            vmin, vmax = float(np.min(clean)), float(np.max(clean))
            if abs(vmax - vmin) <= CSA_PROFILE_MIN_RANGE_EPSILON:
                eps = max(abs(vmax) * CSA_PROFILE_MIN_RANGE_EPSILON, CSA_PROFILE_MIN_RANGE_EPSILON)
                vmin, vmax = vmin - eps, vmax + eps
            return clean, vmin, vmax

        def _region_index_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
            overlay = self._region_overlay_for_display()
            points_count = int(getattr(display_mesh, "n_points", 0) or 0)
            values = np.zeros(points_count, dtype=np.float32)
            if overlay is None or points_count <= 0:
                return values, -1e-6, 1e-6
            try:
                faces = np.asarray(display_mesh.faces.reshape((-1, 4))[:, 1:4], dtype=np.int64)
                for index, region in enumerate(overlay.get("regions", [])):
                    start = max(0, min(int(region.get("start", 0)), len(faces)))
                    end = max(start, min(int(region.get("end", start)), len(faces)))
                    if end <= start:
                        continue
                    used = np.unique(faces[start:end].reshape(-1))
                    values[used] = float(index + 1)
            except Exception:
                values.fill(1.0)
            nonzero = values[values > 0.0]
            if nonzero.size:
                vmin = float(np.min(nonzero))
                vmax = float(np.max(nonzero))
            else:
                vmin, vmax = 0.0, 1.0
            if abs(vmax - vmin) <= 1e-9:
                vmin -= 1e-6
                vmax += 1e-6
            return values, vmin, vmax

        def _mesh_for_display(self):
            """Return the mesh with a density-aware Loop subdivision pass count."""
            if self.current_mesh is None:
                return None
            if not getattr(self, "subd_enabled", False):
                return self.current_mesh
            pass_count = subdivision_pass_count(self.current_mesh.n_cells)
            if pass_count == 0:
                return self.current_mesh
            try:
                return self.current_mesh.subdivide(pass_count, subfilter="loop")
            except Exception:
                return self.current_mesh

        def on_subd_toggled(self, checked: bool) -> None:
            """Called when the SubD toggle button is pressed."""
            self.subd_enabled = bool(checked)
            self.apply_render_settings(reset_camera=False)

        def _section_plane_definition(self):
            if self.current_mesh is None:
                return None
            bounds = self._section_bounds()
            if bounds is None:
                return None
            axis_map = {
                "X": ((1.0, 0.0, 0.0), bounds[0], bounds[1]),
                "Y": ((0.0, 1.0, 0.0), bounds[2], bounds[3]),
                "Z": ((0.0, 0.0, 1.0), bounds[4], bounds[5]),
            }
            normal, lower, upper = axis_map.get(getattr(self, "section_axis", "Z"), axis_map["Z"])
            ratio = float(getattr(self, "section_position", 0)) / float(SECTION_POSITION_SCALE)
            ratio = max(0.0, min(1.0, ratio))
            position = lower + (upper - lower) * ratio
            origin = (
                position if normal[0] else (bounds[0] + bounds[1]) * 0.5,
                position if normal[1] else (bounds[2] + bounds[3]) * 0.5,
                position if normal[2] else (bounds[4] + bounds[5]) * 0.5,
            )
            return normal, origin

        def _section_bounds(self):
            mesh = getattr(self, "current_mesh", None)
            if mesh is None:
                return None
            fallback = tuple(float(value) for value in mesh.bounds)
            model = getattr(self, "current_model", None)
            grid_min = getattr(model, "grid_min", None)
            grid_max = getattr(model, "grid_max", None)
            if grid_min is None or grid_max is None:
                return fallback
            return self._section_grid_bounds_or_fallback(grid_min, grid_max, fallback)

        @staticmethod
        def _section_grid_bounds_or_fallback(grid_min, grid_max, fallback):
            try:
                lower = np.asarray(grid_min, dtype=np.float32).reshape(-1)
                upper = np.asarray(grid_max, dtype=np.float32).reshape(-1)
            except (TypeError, ValueError):
                return fallback
            if lower.size < 3 or upper.size < 3:
                return fallback
            if not (np.all(np.isfinite(lower[:3])) and np.all(np.isfinite(upper[:3]))):
                return fallback
            if not np.all(upper[:3] > lower[:3]):
                return fallback
            return (float(lower[0]), float(upper[0]), float(lower[1]), float(upper[1]), float(lower[2]), float(upper[2]))

        def _apply_fast_section_plane(self, render: bool = True) -> bool:
            if getattr(self, "current_solid_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)
                return True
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
                self._clear_section_cap_actor()
                self.section_area = 0.0
                self.section_area_is_exact = False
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
            cap_mesh = None
            if getattr(self, "section_cap_enabled", False):
                cap_mesh, area_exact = self._section_cap_mesh_with_quality(normal, origin)
                self.section_area = self._section_cap_area(cap_mesh) if area_exact else 0.0
                self.section_area_is_exact = bool(area_exact)
            else:
                self.section_area = 0.0
                self.section_area_is_exact = False
            try:
                import vtk

                for mapper in mappers:
                    plane = vtk.vtkPlane()
                    plane.SetNormal(*normal)
                    plane.SetOrigin(*origin)
                    mapper.AddClippingPlane(plane)
                if getattr(self, "section_cap_enabled", False):
                    self._sync_section_cap_actor(normal, origin, cap_mesh)
                if render:
                    self.plotter.render()
                    self._refresh_embedded_preview()
                return True
            except Exception:
                return False

        def _clear_section_cap_actor(self) -> None:
            actor = getattr(self, "current_section_cap_actor", None)
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            if actor is not None and renderer is not None:
                try:
                    renderer.RemoveActor(actor)
                except Exception:
                    pass
            self.current_section_cap_actor = None

        def _sync_section_cap_actor(self, normal, origin, cap_mesh=None) -> None:
            self._clear_section_cap_actor()
            if not getattr(self, "section_cap_enabled", False):
                return
            if cap_mesh is None:
                cap_mesh, _ = self._section_cap_mesh_with_quality(normal, origin)
            if cap_mesh is None or cap_mesh.n_cells == 0:
                return
            try:
                import vedo

                actor_mesh = self._section_cap_actor_mesh(vedo, cap_mesh)
                actor_mesh.lighting("off")
                self.plotter.add(actor_mesh)
                self.current_section_cap_actor = actor_mesh.actor
            except Exception:
                self.current_section_cap_actor = None

        def _section_cap_actor_mesh(self, vedo, cap_mesh):
            color = self._section_cap_render_color()
            actor_mesh = vedo.Mesh(cap_mesh, c=color, alpha=0.92)
            self._apply_physical_core_section_cap_colors(actor_mesh, cap_mesh)
            return actor_mesh

        def _section_cap_render_color(self) -> str:
            configured = str(getattr(self, "section_cap_color", SECTION_CAP_COLOR) or SECTION_CAP_COLOR)
            if configured != SECTION_CAP_MATERIAL_COLOR:
                return configured
            material_color = getattr(self, "_current_material_render_color", None)
            if callable(material_color) and hasattr(self, "current_color") and hasattr(self, "current_tone"):
                return str(material_color())
            return str(getattr(self, "current_color", MODEL_COLOR) or MODEL_COLOR)

        def _section_cap_uses_material_color(self) -> bool:
            configured = str(getattr(self, "section_cap_color", SECTION_CAP_COLOR) or SECTION_CAP_COLOR)
            return configured == SECTION_CAP_MATERIAL_COLOR

        def _refresh_section_cap_for_material_color(self, render: bool = True) -> None:
            if not self._section_cap_uses_material_color():
                return
            if not (getattr(self, "section_enabled", False) and getattr(self, "section_cap_enabled", False)):
                return
            if getattr(self, "current_mesh", None) is None:
                return
            self._apply_fast_section_plane(render=render)

        def _apply_physical_core_section_cap_colors(self, actor_mesh, cap_mesh) -> bool:
            overlay = self._section_cap_physical_core_overlay()
            if overlay is None:
                return False
            centers = self._section_cap_cell_centers(cap_mesh)
            if centers is None:
                return False
            import pyvista as pv

            colors = _physical_core_overlay_colors(
                pv,
                overlay.get("structures", []),
                centers,
                cap_mesh.bounds,
                int(cap_mesh.n_cells),
            )
            self._set_direct_cell_rgba_colors(actor_mesh, colors)
            return True

        def _section_cap_physical_core_overlay(self):
            overlay_provider = getattr(self, "_sequential_overlay_for_display", None)
            if overlay_provider is None:
                return None
            overlay = overlay_provider()
            if not overlay or not _is_physical_core_overlay(overlay):
                return None
            return overlay

        @staticmethod
        def _section_cap_cell_centers(cap_mesh):
            try:
                faces = np.asarray(cap_mesh.faces, dtype=np.int64).reshape((-1, 4))[:, 1:4]
                points = np.asarray(cap_mesh.points, dtype=np.float32)
                return points[faces].mean(axis=1)
            except Exception:
                return None

        def _section_cap_area(self, cap_mesh) -> float:
            if cap_mesh is None or getattr(cap_mesh, "n_cells", 0) == 0:
                return 0.0
            try:
                return float(cap_mesh.area)
            except Exception:
                return 0.0

        def _section_cap_mesh(self, normal, origin):
            return self._section_cap_mesh_with_quality(normal, origin)[0]

        def _section_cap_mesh_with_quality(self, normal, origin):
            mesh = getattr(self, "current_mesh", None)
            if mesh is None or mesh.n_points == 0:
                return None, False
            field_mesh = self._section_cap_field_mesh(normal, origin)
            if field_mesh is not None and field_mesh.n_cells > 0:
                return field_mesh, True
            section_lines = self._section_cap_lines(mesh, normal, origin)
            cap_mesh = self._section_fill_polygon_mesh(section_lines, normal) if section_lines is not None else None
            if cap_mesh is not None and cap_mesh.n_cells > 0:
                return cap_mesh, True
            if cap_mesh is None or cap_mesh.n_cells == 0:
                if self._section_should_cap_solid():
                    return self._section_fill_slab_mesh(mesh, normal, origin), False
                return None, False
            return cap_mesh, True

        def _section_cap_field_mesh(self, normal, origin):
            signed_field = self._section_signed_field()
            if signed_field is None:
                return None
            axis_index = int(np.argmax(np.abs(np.asarray(normal, dtype=float))))
            shape = np.asarray(signed_field.shape, dtype=np.int32)
            if signed_field.ndim != 3 or shape[axis_index] < 2:
                return None
            grid_min = np.asarray(getattr(self.current_model, "grid_min", (0.0, 0.0, 0.0)), dtype=np.float32)
            grid_max = np.asarray(getattr(self.current_model, "grid_max", (0.0, 0.0, 0.0)), dtype=np.float32)
            plane_value = float(np.clip(origin[axis_index], grid_min[axis_index], grid_max[axis_index]))
            slice_values = self._section_axis_slice_values(signed_field, axis_index, plane_value, grid_min, grid_max)
            return self._section_slice_mask_mesh(axis_index, plane_value, grid_min, grid_max, slice_values)

        @staticmethod
        def _section_axis_slice_values(field, axis_index, plane_value, grid_min, grid_max):
            upscale = max(int(SECTION_CAP_FIELD_UPSCALE), 1)
            if upscale > 1:
                return RenderSectionMixin._section_sampled_slice_values(field, axis_index, plane_value, grid_min, grid_max)
            axis_size = int(field.shape[axis_index])
            span = max(float(grid_max[axis_index] - grid_min[axis_index]), 1e-6)
            coord = (float(plane_value) - float(grid_min[axis_index])) / span * max(axis_size - 1, 1)
            lower = int(np.clip(np.floor(coord), 0, axis_size - 1))
            upper = min(lower + 1, axis_size - 1)
            weight = np.float32(coord - lower)
            lower_slice = np.take(field, lower, axis=axis_index)
            upper_slice = np.take(field, upper, axis=axis_index)
            return ((1.0 - weight) * lower_slice + weight * upper_slice).astype(np.float32, copy=False)

        @staticmethod
        def _section_sampled_slice_values(field, axis_index, plane_value, grid_min, grid_max):
            sample_points, sample_shape = RenderSectionMixin._section_cap_sample_points(
                axis_index=axis_index,
                plane_value=plane_value,
                grid_min=grid_min,
                grid_max=grid_max,
                grid_shape=np.asarray(field.shape, dtype=np.int32),
            )
            return RenderSectionMixin._sample_field_values(field, sample_points, grid_min, grid_max).reshape(sample_shape)

        @staticmethod
        def _sample_field_values(field, vertices, grid_min, grid_max):
            values = np.asarray(field, dtype=np.float32)
            grid_shape = np.asarray(values.shape, dtype=np.int32)
            span = np.maximum(grid_max - grid_min, 1e-6)
            coords = np.clip((vertices - grid_min) / span, 0.0, 1.0) * np.maximum(grid_shape - 1, 1)
            lower = np.floor(coords).astype(np.int32)
            upper = np.minimum(lower + 1, np.maximum(grid_shape - 1, 0))
            return RenderSectionMixin._sample_field_values_at_coords(values, lower, upper, coords - lower)

        @staticmethod
        def _sample_field_values_at_coords(values, lower, upper, weights):
            x0, y0, z0 = lower[:, 0], lower[:, 1], lower[:, 2]
            x1, y1, z1 = upper[:, 0], upper[:, 1], upper[:, 2]
            wx, wy, wz = weights[:, 0], weights[:, 1], weights[:, 2]
            c00 = values[x0, y0, z0] * (1.0 - wx) + values[x1, y0, z0] * wx
            c10 = values[x0, y1, z0] * (1.0 - wx) + values[x1, y1, z0] * wx
            c01 = values[x0, y0, z1] * (1.0 - wx) + values[x1, y0, z1] * wx
            c11 = values[x0, y1, z1] * (1.0 - wx) + values[x1, y1, z1] * wx
            c0 = c00 * (1.0 - wy) + c10 * wy
            c1 = c01 * (1.0 - wy) + c11 * wy
            return (c0 * (1.0 - wz) + c1 * wz).astype(np.float32, copy=False)

        def _section_signed_field(self):
            model = getattr(self, "current_model", None)
            if model is None:
                return None
            field = getattr(model, "field_view_field", None)
            label = str(getattr(model, "field_view_label", "") or "")
            if isinstance(field, np.ndarray) and field.ndim == 3 and label == "Signed Field":
                return np.asarray(field, dtype=np.float32)
            if isinstance(field, np.ndarray) and field.ndim == 3 and label == "Implicit Field":
                thickness = np.asarray(getattr(model, "thickness_field", 0.0), dtype=np.float32)
                return np.abs(field).astype(np.float32, copy=False) - thickness
            return None

        @staticmethod
        def _section_slice_mask_mesh(axis_index, plane_value, grid_min, grid_max, slice_values):
            cell_values = 0.25 * (
                slice_values[:-1, :-1] + slice_values[1:, :-1] + slice_values[:-1, 1:] + slice_values[1:, 1:]
            )
            solid_cells = np.argwhere(cell_values <= 0.0)
            if solid_cells.size == 0:
                return None
            import pyvista as pv

            remaining_axes = [index for index in range(3) if index != axis_index]
            u_axis, v_axis = remaining_axes[0], remaining_axes[1]
            u_values = np.linspace(grid_min[u_axis], grid_max[u_axis], slice_values.shape[0], dtype=np.float32)
            v_values = np.linspace(grid_min[v_axis], grid_max[v_axis], slice_values.shape[1], dtype=np.float32)
            return RenderSectionMixin._section_cells_to_mesh(
                axis_index,
                u_axis,
                v_axis,
                plane_value,
                u_values,
                v_values,
                solid_cells,
                pv,
            )

        @staticmethod
        def _section_cap_sample_points(axis_index, plane_value, grid_min, grid_max, grid_shape):
            upscale = max(int(SECTION_CAP_FIELD_UPSCALE), 1)
            remaining_axes = [index for index in range(3) if index != axis_index]
            u_axis, v_axis = remaining_axes[0], remaining_axes[1]
            u_count = max((int(grid_shape[u_axis]) - 1) * upscale + 1, 2)
            v_count = max((int(grid_shape[v_axis]) - 1) * upscale + 1, 2)
            u_values = np.linspace(grid_min[u_axis], grid_max[u_axis], u_count, dtype=np.float32)
            v_values = np.linspace(grid_min[v_axis], grid_max[v_axis], v_count, dtype=np.float32)
            uu, vv = np.meshgrid(u_values, v_values, indexing="ij")
            points = np.zeros((u_count * v_count, 3), dtype=np.float32)
            points[:, axis_index] = plane_value
            points[:, u_axis] = uu.reshape(-1)
            points[:, v_axis] = vv.reshape(-1)
            return points, (u_count, v_count)

        @staticmethod
        def _section_cells_to_mesh(axis_index, u_axis, v_axis, plane_value, u_values, v_values, solid_cells, pv):
            vertices = RenderSectionMixin._section_grid_vertices(
                axis_index, u_axis, v_axis, plane_value, u_values, v_values
            )
            faces = RenderSectionMixin._section_grid_faces(len(v_values), solid_cells)
            return pv.PolyData(vertices, faces.reshape(-1))

        @staticmethod
        def _section_grid_vertices(axis_index, u_axis, v_axis, plane_value, u_values, v_values):
            uu, vv = np.meshgrid(u_values, v_values, indexing="ij")
            vertices = np.zeros((len(u_values) * len(v_values), 3), dtype=np.float32)
            vertices[:, axis_index] = plane_value
            vertices[:, u_axis] = uu.reshape(-1)
            vertices[:, v_axis] = vv.reshape(-1)
            return vertices

        @staticmethod
        def _section_grid_faces(v_count, solid_cells):
            base = solid_cells[:, 0] * int(v_count) + solid_cells[:, 1]
            faces = np.zeros((int(len(solid_cells)) * 2, 4), dtype=np.int32)
            faces[:, 0] = 3
            faces[0::2, 1:] = np.column_stack((base, base + v_count, base + 1))
            faces[1::2, 1:] = np.column_stack((base + v_count, base + v_count + 1, base + 1))
            return faces

        def _section_cap_lines(self, mesh, normal, origin):
            try:
                normal_vector = np.asarray(normal, dtype=float)
                if np.linalg.norm(normal_vector) <= 1e-9:
                    return None
                section_lines = mesh.slice(
                    normal=normal_vector,
                    origin=tuple(float(value) for value in origin),
                    contour=False,
                    generate_triangles=False,
                )
                if section_lines.n_points < SECTION_CAP_MIN_SLICE_POINTS or section_lines.n_cells == 0:
                    return None
                return section_lines.extract_all_edges().clean()
            except Exception:
                return None

        @staticmethod
        def _section_fill_polygon_mesh(section_lines, normal):
            try:
                normal_vector = np.asarray(normal, dtype=float)
                normal_norm = np.linalg.norm(normal_vector)
                if normal_norm <= 1e-9:
                    return None
                normal_unit = normal_vector / normal_norm
                import pyvista as pv

                connected = section_lines.connectivity()
                region_ids = np.unique(np.asarray(connected.point_data["RegionId"], dtype=np.int32))
                pieces = []
                orientations = []
                for region_id in region_ids:
                    region = connected.threshold(
                        [float(region_id), float(region_id)],
                        scalars="RegionId",
                        preference="point",
                    )
                    if region.n_points < SECTION_CAP_MIN_SLICE_POINTS or region.n_cells == 0:
                        continue
                    polygon = (
                        region.delaunay_2d(
                            tol=SECTION_CAP_DUAL_FILL_TOLERANCE,
                            alpha=SECTION_CAP_DUAL_FILL_ALPHA,
                        )
                        .triangulate()
                        .clean()
                    )
                    if polygon.n_points >= SECTION_CAP_MIN_SLICE_POINTS and polygon.n_cells > 0:
                        orientation = RenderSectionMixin._section_polygon_orientation(
                            polygon=polygon,
                            normal=normal_unit,
                        )
                        if abs(orientation) > SECTION_CAP_NORMAL_SIGN_EPSILON:
                            pieces.append(polygon)
                            orientations.append(orientation)
                if not pieces:
                    return None
                dominant_sign = float(np.sign(np.sum(orientations)))
                if dominant_sign == 0:
                    return pv.merge(pieces, merge_points=True)
                filtered = [
                    polygon
                    for polygon, orientation in zip(pieces, orientations)
                    if float(np.sign(orientation)) == dominant_sign
                ]
                if not filtered:
                    filtered = pieces
                if len(filtered) == 1:
                    return filtered[0]
                return pv.merge(filtered, merge_points=True)
            except Exception:
                return None

        @staticmethod
        def _section_polygon_orientation(polygon, normal):
            try:
                np_normal = np.asarray(normal, dtype=float)
                if np_normal.shape != (3,) or polygon.n_cells == 0:
                    return 0.0
                faces = np.asarray(polygon.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
                points = np.asarray(polygon.points, dtype=np.float32)
                signed_area = 0.0
                for triangle in faces:
                    a = points[triangle[0]]
                    b = points[triangle[1]]
                    c = points[triangle[2]]
                    signed_area += np.dot(np.cross(b - a, c - a), np_normal)
                return float(signed_area)
            except Exception:
                return 0.0

        def _section_fill_slab_mesh(self, mesh, normal, origin):
            try:
                import pyvista as pv

                bounds = mesh.bounds
                thickness = self._section_cap_thickness(mesh)
                axis_index = int(np.argmax(np.abs(np.asarray(normal, dtype=float))))
                slab_bounds = [float(value) for value in bounds]
                lower_index = axis_index * 2
                position = float(origin[axis_index])
                slab_bounds[lower_index] = position - thickness * 0.5
                slab_bounds[lower_index + 1] = position + thickness * 0.5
                return pv.Cube(bounds=tuple(slab_bounds)).triangulate().clean()
            except Exception:
                return None

        @staticmethod
        def _section_cap_thickness(mesh) -> float:
            bounds = mesh.bounds
            spans = np.asarray([bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4]])
            return max(float(np.linalg.norm(spans)) * SECTION_CAP_THICKNESS_RATIO, 1e-5)

        def _section_should_cap_solid(self) -> bool:
            profile = getattr(self.current_model, "profile", None)
            if not isinstance(profile, dict):
                return False
            if "section_cap_solid" in profile:
                return float(profile.get("section_cap_solid", 0.0) or 0.0) > 0.5
            if "solid" in profile:
                return float(profile.get("solid", 0.0) or 0.0) > 0.5
            return float(profile.get("section_cap_solid", 0.0) or 0.0) > 0.5

        def _sample_scalar_field_on_vertices(self, field: np.ndarray, vertices: np.ndarray | None = None) -> np.ndarray:
            vertices = np.asarray(self.current_model.vertices if vertices is None else vertices, dtype=np.float32)
            values = np.asarray(field, dtype=np.float32)
            grid_min = np.asarray(self.current_model.grid_min, dtype=np.float32)
            grid_max = np.asarray(self.current_model.grid_max, dtype=np.float32)
            grid_shape = np.asarray(self.current_model.grid_shape, dtype=np.int32)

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

        def _apply_sandwich_panel_scalar_override(self, values: np.ndarray, vertices: np.ndarray) -> np.ndarray:
            profile = getattr(self.current_model, "profile", None)
            if not isinstance(profile, dict):
                return values
            try:
                thickness = float(profile.get("sandwich_panel_thickness", 0.0) or 0.0)
                panel_scalar = float(profile.get("sandwich_panel_visual_scalar"))
            except (TypeError, ValueError):
                return values
            if thickness <= 0.0 or not np.isfinite(panel_scalar):
                return values
            grid_min = np.asarray(getattr(self.current_model, "grid_min", (0.0, 0.0, 0.0)), dtype=np.float32)
            grid_max = np.asarray(getattr(self.current_model, "grid_max", (0.0, 0.0, 0.0)), dtype=np.float32)
            if grid_min.size < 3 or grid_max.size < 3:
                return values
            axis = str(profile.get("sandwich_axis", "z")).lower()
            axis_index = {"x": 0, "y": 1, "z": 2}.get(axis, 2)
            axis_values = np.asarray(vertices, dtype=np.float32)[:, axis_index]
            tolerance = max(float(thickness) * 0.03, 1e-5)
            bottom_limit = float(grid_min[axis_index]) + thickness + tolerance
            top_limit = float(grid_max[axis_index]) - thickness - tolerance
            panel_mask = (axis_values <= bottom_limit) | (axis_values >= top_limit)
            if not np.any(panel_mask):
                return values
            adjusted = np.array(values, dtype=np.float32, copy=True)
            adjusted[panel_mask] = panel_scalar
            return adjusted

        def _gradient_values_for_vertices(self, vertices: np.ndarray | None = None) -> tuple[np.ndarray, float, float]:
            field, _label = self._active_scalar_field()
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
            if self._active_scalar_overlay_mode() != "csa":
                values = self._apply_sandwich_panel_scalar_override(values, vertices)
            if abs(vmax - vmin) <= 1e-9:
                eps = max(abs(vmax) * 1e-6, 1e-6)
                vmin -= eps
                vmax += eps
            return values, vmin, vmax

        def _update_gradient_overlay_labels(self) -> None:
            return

        def _add_plotly_style_axes_box(self) -> None:
            return

        def _configure_preview_lights(self) -> None:
            import pyvista as pv

            az_value = (
                self.light_az_slider.value()
                if hasattr(self, "light_az_slider")
                else _azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES)
            )
            el_value = (
                self.light_el_slider.value()
                if hasattr(self, "light_el_slider")
                else _elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES)
            )
            az = np.radians(_slider_to_azimuth(az_value))
            el = np.radians(_slider_to_elevation(el_value))
            positions = preview_light_positions(float(az), float(el))
            intensities = preview_light_intensities(self.current_lighting)
            self.key_light = pv.Light(
                position=positions[0], focal_point=PREVIEW_LIGHT_FOCAL_POINT,
                color=PREVIEW_KEY_LIGHT_COLOR, intensity=intensities[0],
            )
            self.fill_lights = [
                pv.Light(position=positions[index], focal_point=PREVIEW_LIGHT_FOCAL_POINT,
                         color=PREVIEW_FILL_LIGHT_COLORS[index - 1], intensity=intensities[index])
                for index in range(1, len(positions))
            ]
            for light in [self.key_light] + self.fill_lights:
                self.plotter.renderer.AddLight(light)
