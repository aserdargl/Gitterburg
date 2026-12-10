from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ui_components.render_host import RenderModelHost

from services.render_scheduler import request_plotter_render

import logging


import numpy as np

from services.mesh_scalar_sampling import sample_volume_field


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
    SECTION_CAP_MATERIAL_COLOR,
    SECTION_CROSS_SECTION_FILL_ALPHA,
    SECTION_CROSS_SECTION_FILL_TOLERANCE,
    SECTION_CROSS_SECTION_MIN_SLICE_POINTS,
    SECTION_CROSS_SECTION_NORMAL_SIGN_EPSILON,
    SECTION_POSITION_SCALE,
)


logger = logging.getLogger(__name__)

class RenderSectionMixin:
        def _cached_gradient_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
            active_mode = self._active_scalar_overlay_mode()
            cache_key = self._make_scalar_field_cache_key(display_mesh, active_mode)
            cached_key = getattr(self, "_scalar_field_cached_key", None)
            cached_value = getattr(self, "_scalar_field_cached_value", None)
            if cached_key == cache_key and cached_value is not None:
                return cached_value
            values = self._scalar_values_for_mode(display_mesh, active_mode)
            self._scalar_field_cached_key = cache_key
            self._scalar_field_cached_value = values
            return values

        def _scalar_values_for_mode(self, display_mesh, active_mode: str):
            if active_mode == "csa":
                return self._csa_values_for_vertices(display_mesh)
            if active_mode == "field":
                return self._field_scalar_values(display_mesh)
            return self._gradient_scalar_values(display_mesh)

        def _scalar_values_for_meshes(self, display_meshes, active_mode: str):
            meshes = tuple(display_meshes)
            if active_mode == "csa" and meshes:
                return self._csa_values_for_meshes(meshes)
            results = tuple(self._scalar_values_for_mode(mesh, active_mode) for mesh in meshes)
            return self._normalize_scalar_mesh_ranges(results)

        def _csa_values_for_meshes(self, meshes):
            profile = self._csa_profile_values(meshes[0])
            values = tuple(self._csa_values_from_profile(mesh, profile) for mesh in meshes)
            return self._normalize_scalar_mesh_ranges(tuple(self._bounded_scalar_range(item) for item in values))

        def _csa_values_from_profile(self, display_mesh, profile) -> np.ndarray:
            vertices = np.asarray(getattr(display_mesh, "points", []), dtype=np.float32)
            if vertices.size == 0:
                return np.asarray([], dtype=np.float32)
            return self._interpolate_csa_profile(vertices[:, self._csa_axis_index()], profile)

        @staticmethod
        def _normalize_scalar_mesh_ranges(results):
            if not results:
                return (), 0.0, 1.0
            vmin = min(float(result[1]) for result in results)
            vmax = max(float(result[2]) for result in results)
            return tuple(result[0] for result in results), vmin, vmax

        def _field_scalar_values(self, display_mesh):
            field, _label = self._active_scalar_field("field")
            if field is None and self._region_invisibility_field_available():
                return self._region_index_values_for_vertices(display_mesh)
            return self._gradient_vertex_values(display_mesh)

        def _gradient_scalar_values(self, display_mesh):
            field, _label = self._active_scalar_field("gradient")
            if field is None and self._cad_region_scalar_fallback_available("gradient"):
                return self._region_index_values_for_vertices(display_mesh)
            return self._gradient_vertex_values(display_mesh)

        def _gradient_vertex_values(self, display_mesh):
            points = np.asarray(display_mesh.points, dtype=np.float32)
            return self._gradient_values_for_vertices(points)

        def _csa_data_available(self) -> bool:
            mesh = getattr(self, "current_mesh", None)
            return bool(mesh is not None and getattr(mesh, "n_points", 0) > 0)

        def _csa_values_for_vertices(self, display_mesh) -> tuple[np.ndarray, float, float]:
            profile = self._csa_profile_values(display_mesh)
            return self._bounded_scalar_range(self._csa_values_from_profile(display_mesh, profile))

        def _csa_profile_values(self, display_mesh) -> tuple[np.ndarray, np.ndarray]:
            cache_key = self._csa_profile_cache_key(display_mesh)
            cached = getattr(self, "_csa_profile_cache", None)
            if cached is not None and cached[0] == cache_key:
                return cached[1]
            bounds = self._csa_profile_bounds(display_mesh)
            axis_index = self._csa_axis_index()
            start, end = bounds[axis_index * 2], bounds[axis_index * 2 + 1]
            positions = np.linspace(start, end, CSA_PROFILE_SAMPLE_COUNT, dtype=np.float32)
            areas = np.asarray([self._csa_area_at_z(float(value)) for value in positions], dtype=np.float32)
            profile = positions, areas
            self._csa_profile_cache = cache_key, profile
            return profile

        def _csa_profile_cache_key(self, display_mesh) -> tuple:
            parts = getattr(self, "current_mesh_parts", ()) or ()
            return id(display_mesh), tuple(map(id, parts)), self._csa_profile_bounds(display_mesh), CSA_PROFILE_SAMPLE_COUNT

        def _csa_profile_bounds(self, display_mesh) -> tuple[float, ...]:
            model = getattr(self, "current_model", None)
            bounds_provider = getattr(self, "_chunked_bounds", None)
            if getattr(model, "mesh_chunks", ()) and callable(bounds_provider):
                return bounds_provider()
            return tuple(float(value) for value in getattr(display_mesh, "bounds", (0, 0, 0, 0, 0, 0)))

        @staticmethod
        def _csa_axis_index() -> int:
            return {"X": 0, "Y": 1, "Z": 2}.get(CSA_PROFILE_AXIS, 2)

        def _csa_area_at_z(self, z_value: float) -> float:
            normal = np.asarray((0.0, 0.0, 1.0), dtype=np.float32)
            origin = self._csa_origin(z_value)
            area, area_is_exact = self._cross_section_area_with_quality(normal, origin)
            return area if area_is_exact else 0.0

        def _csa_origin(self, z_value: float) -> tuple[float, float, float]:
            bounds = self._csa_profile_bounds(self.current_mesh)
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
            """Return the generated source mesh without a visual-refine fallback."""
            return self.current_mesh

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
            if (getattr(self, "section_enabled", False)
                    and getattr(self, "_rendered_display_mesh_id", None) == id(getattr(getattr(self, "current_model", None), "periodic_display", None))):
                self.apply_render_settings(reset_camera=False)
                return True
            actors = list(getattr(self, "current_region_mesh_actors", []) or [])
            actor = getattr(self, "current_mesh_actor", None)
            if actor is not None and all(actor is not item for item in actors):
                actors.append(actor)
            if not actors:
                return False
            mappers = self._section_mappers(actors)
            if not mappers:
                return False
            if not getattr(self, "section_enabled", False):
                self._clear_section_cap_actor()
                self._clear_section_clipping_planes(mappers)
                self._pending_section_area_request = None
                self.section_area = 0.0
                self.section_area_is_exact = False
                if render:
                    try:
                        request_plotter_render(self.plotter)
                        self._refresh_embedded_preview()
                    except Exception:
                        logger.warning('Failed to refresh render after clearing section planes', exc_info=True)
                return True
            plane_data = self._section_plane_definition()
            if plane_data is None:
                return False
            normal, origin = plane_data
            try:
                self._sync_section_clipping_planes(mappers, normal, origin)
                self._clear_section_cap_actor()
                if render:
                    request_plotter_render(self.plotter)
                    self._refresh_embedded_preview()
                self._request_section_area(normal, origin, render=render)
                return True
            except Exception:
                return False

        def _request_section_area(self, normal, origin, *, render: bool) -> None:
            cap_enabled = getattr(self, "section_cap_enabled", False)
            if not cap_enabled and (not render or getattr(self, "_section_interaction_active", False)):
                return
            schedule_area = getattr(self, "_schedule_section_area_update", None)
            if callable(schedule_area):
                schedule_area(normal, origin)

        def _clear_section_cap_actor(self) -> None:
            actor = getattr(self, "current_section_cap_actor", None)
            if actor is not None:
                self.plotter.renderer.RemoveActor(actor)
                self.current_section_cap_actor = None

        def _show_section_cap_mesh(self, mesh) -> None:
            self._clear_section_cap_actor()
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            if renderer is None or mesh is None or not mesh.n_cells:
                return
            from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

            mapper = vtkPolyDataMapper()
            mapper.SetInputData(mesh)
            mapper.ScalarVisibilityOff()
            actor = vtkActor()
            actor.SetMapper(mapper)
            actor.PickableOff()
            actor.GetProperty().LightingOff()
            self._style_section_cap_actor(actor)
            renderer.AddActor(actor)
            self.current_section_cap_actor = actor
            request_plotter_render(self.plotter)
            self._refresh_embedded_preview()

        def _section_cap_render_color(self) -> str:
            color = getattr(self, "section_cap_color", SECTION_CAP_COLOR)
            if color != SECTION_CAP_MATERIAL_COLOR:
                return color
            material = getattr(self, "_current_material_render_color", None)
            if callable(material) and hasattr(self, "current_tone"):
                return material()
            return getattr(self, "current_color", MODEL_COLOR)

        def _style_section_cap_actor(self, actor) -> None:
            from pyvista import Color

            actor.GetProperty().SetColor(*Color(self._section_cap_render_color()).float_rgb)

        @staticmethod
        def _section_mappers(actors) -> list:
            mappers = []
            for actor in actors:
                mapper = actor.GetMapper()
                if mapper is not None and all(mapper is not item for item in mappers):
                    mappers.append(mapper)
            return mappers

        def _sync_section_clipping_planes(self, mappers, normal, origin) -> None:
            import vtk

            cached = getattr(self, "_section_clipping_planes", {})
            active = {}
            for mapper in mappers:
                plane = cached.get(id(mapper), (None, None))[1]
                if plane is None:
                    mapper.RemoveAllClippingPlanes()
                    plane = vtk.vtkPlane()
                    mapper.AddClippingPlane(plane)
                plane.SetNormal(*normal)
                plane.SetOrigin(*origin)
                plane.Modified()
                active[id(mapper)] = mapper, plane
            self._section_clipping_planes = active

        def _clear_section_clipping_planes(self, mappers=()) -> None:
            cached = getattr(self, "_section_clipping_planes", {})
            targets = tuple(mappers) or tuple(item[0] for item in cached.values())
            for mapper in targets:
                mapper.RemoveAllClippingPlanes()
            self._section_clipping_planes = {}

        def _cross_section_area(self, section_mesh) -> float:
            if section_mesh is None or getattr(section_mesh, "n_cells", 0) == 0:
                return 0.0
            try:
                return float(section_mesh.area)
            except Exception:
                return 0.0

        def _cross_section_area_with_quality(self, normal, origin) -> tuple[float, bool]:
            section_mesh, is_exact = self._cross_section_mesh_with_quality(normal, origin)
            return self._cross_section_area(section_mesh), is_exact

        def _cross_section_mesh(self, normal, origin):
            return self._cross_section_mesh_with_quality(normal, origin)[0]

        def _cross_section_mesh_with_quality(self: "RenderModelHost", normal, origin):
            mesh = getattr(self, "current_mesh", None)
            if mesh is None or mesh.n_points == 0:
                return None, False
            parts = getattr(self, "current_mesh_parts", ()) or ()
            return self._surface_cross_section_mesh(parts if parts and parts[0] is mesh else (mesh,), normal, origin)

        def _surface_cross_section_mesh(self, parts, normal, origin):
            from services.surface_section_cap import native_surface_section

            native = native_surface_section(parts, normal, origin)
            if native is not None:
                return native
            lines = [self._cross_section_lines(part, normal, origin) for part in parts]
            lines = [part for part in lines if part is not None]
            if not lines:
                return None, False
            section_lines = lines[0]
            if len(lines) > 1:
                from pyvista import merge

                section_lines = merge(lines).clean()
            section_mesh = self._section_fill_polygon_mesh(section_lines, normal)
            return (section_mesh, True) if section_mesh is not None and section_mesh.n_cells > 0 else (None, False)

        def _cross_section_lines(self, mesh, normal, origin):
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
                if section_lines.n_points < 2 or section_lines.n_cells == 0:
                    return None
                return section_lines.extract_all_edges().clean()
            except Exception:
                return None

        @staticmethod
        def _section_fill_polygon_mesh(section_lines, normal):
            """Triangulate all planar contours together, preserving holes and islands."""
            try:
                import pyvista as pv
                from vtkmodules.vtkFiltersGeneral import vtkContourTriangulator

                triangulator = vtkContourTriangulator()
                triangulator.SetInputData(section_lines.clean())
                triangulator.Update()
                polygon = pv.wrap(triangulator.GetOutput()).triangulate().clean()
                if not triangulator.GetTriangulationError() and polygon.n_cells > 0:
                    return polygon
            except Exception:
                logger.debug("Contour triangulation failed; using legacy section fill", exc_info=True)
            return RenderSectionMixin._section_fill_polygon_mesh_fallback(section_lines, normal)

        @staticmethod
        def _section_fill_polygon_mesh_fallback(section_lines, normal):
            """Retain the legacy reconstruction when contour triangulation fails."""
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
                    if region.n_points < SECTION_CROSS_SECTION_MIN_SLICE_POINTS or region.n_cells == 0:
                        continue
                    polygon = (
                        region.delaunay_2d(
                            tol=SECTION_CROSS_SECTION_FILL_TOLERANCE,
                            alpha=SECTION_CROSS_SECTION_FILL_ALPHA,
                        )
                        .triangulate()
                        .clean()
                    )
                    if polygon.n_points >= SECTION_CROSS_SECTION_MIN_SLICE_POINTS and polygon.n_cells > 0:
                        orientation = RenderSectionMixin._section_polygon_orientation(
                            polygon=polygon,
                            normal=normal_unit,
                        )
                        if abs(orientation) > SECTION_CROSS_SECTION_NORMAL_SIGN_EPSILON:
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

        def _sample_scalar_field_on_vertices(self, field: np.ndarray, vertices: np.ndarray | None = None) -> np.ndarray:
            vertices = np.asarray(self.current_model.vertices if vertices is None else vertices, dtype=np.float32)
            grid_min = np.asarray(self.current_model.grid_min, dtype=np.float32)
            grid_max = np.asarray(self.current_model.grid_max, dtype=np.float32)
            return sample_volume_field(field, vertices, grid_min, grid_max)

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
                vmin, vmax = self._cached_volume_field_range(field)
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

        def _cached_volume_field_range(self, field: np.ndarray) -> tuple[float, float]:
            cached = getattr(self, "_scalar_volume_range_cache", None)
            if cached is not None and cached[0] == id(field):
                return cached[1]
            value_range = self._finite_volume_field_range(field)
            self._scalar_volume_range_cache = (id(field), value_range)
            return value_range

        @staticmethod
        def _finite_volume_field_range(field: np.ndarray) -> tuple[float, float]:
            with np.errstate(all="ignore"):
                vmin, vmax = float(np.nanmin(field)), float(np.nanmax(field))
            if not np.isfinite(vmin) or not np.isfinite(vmax):
                return 0.0, 0.0
            return vmin, vmax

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
