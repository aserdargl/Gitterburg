from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ui_components.render_host import RenderModelHost, RenderViewportHost


from services.render_scheduler import request_plotter_render

import logging
import importlib


import numpy as np

from services.core_layer_geometry import core_layer_volume_priority_items
from services.import_preview_mesh import IMPORT_PREVIEW_PRESERVE_COLORS_KEY
from services.merge_coordinate import build_merge_coordinate, normalized_merge_axis_label
from services.model_service_constants import (
    CORE_LAYER_CARTESIAN,
    CORE_LAYER_CYLINDRICAL,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SPHERICAL,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_BOX,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
    FUSION_RESULT_MODES,
    FUSION_VOLUME_ORDER_KEY,
)
from services.multiple_design_constants import (
    MULTIPLE_REGION_FACE_INDICES_KEY,
    MULTIPLE_REGION_SUBREGIONS_KEY,
)
from services.multiple_selection_highlight import apply_selected_region_highlight, selected_region_highlight_color
from ui_components.render_mesh_factory import create_render_mesh
from ui_components.render_scalar_settings_mixin import RenderScalarSettingsMixin
from ui_components.render_style_constants import (
    REGION_RENDER_COLORS,
)


logger = logging.getLogger(__name__)

OPAQUE_ALPHA = 255
CORE_LAYER_RENDER_BOX_TOLERANCE_RATIO = 1.0e-4
CORE_LAYER_RENDER_BOX_TOLERANCE_MIN = 1.0e-5


def _scaled_xy_box_bounds(center: tuple[float, float, float], half: tuple[float, float, float], scale: float) -> tuple[float, ...]:
    sx, sy = (max(float(value) * float(scale), 1e-6) for value in half[:2])
    sz = max(float(half[2]), 1e-6)
    cx, cy, cz = center
    return (cx - sx, cx + sx, cy - sy, cy + sy, cz - sz, cz + sz)


def _physical_xy_box_bounds(center: tuple[float, float, float], half_size: float, height: float) -> tuple[float, ...]:
    sx = sy = max(float(half_size), 1e-6)
    sz = max(float(height) * 0.5, 1e-6)
    cx, cy, cz = center
    return (cx - sx, cx + sx, cy - sy, cy + sy, cz - sz, cz + sz)


def _physical_box_bounds(structure: dict) -> tuple[float, ...]:
    cx, cy, cz = _physical_box_center(structure, "")
    sx, sy, sz = _physical_box_size(structure, "")
    return (cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5, cz - sz * 0.5, cz + sz * 0.5)


def _is_physical_core_overlay(overlay: dict) -> bool:
    structures = overlay.get("structures", [])
    axis = normalized_merge_axis_label(str(overlay.get("axis", "Z")))
    return axis == CORE_LAYER_CARTESIAN and any(_is_physical_core_structure(structure) for structure in structures)


def _is_physical_core_structure(structure: dict) -> bool:
    return CORE_LAYER_RANGE_TO_KEY in structure or CORE_LAYER_CENTER_X_KEY in structure


def _physical_core_overlay_colors(
    pv, structures: list, centers: np.ndarray, bounds: tuple, face_count: int,
    fusion_sequence: bool = False,
) -> np.ndarray:
    colors = np.zeros((face_count, 4), dtype=np.uint8)
    colors[:, :] = _physical_core_fallback_rgba(pv, structures)
    if any(CORE_LAYER_CENTER_X_KEY in structure for structure in structures):
        painter = _paint_fusion_volume_colors if fusion_sequence else _paint_physical_core_box_colors
        painter(pv, colors, centers, structures)
        return colors
    coord = _physical_core_xy_coordinate(centers, bounds)
    z_coord = np.abs(centers[:, 2] - ((bounds[4] + bounds[5]) * 0.5))
    _paint_physical_core_coating_colors(pv, colors, coord, structures)
    for index, structure in enumerate(structures):
        _paint_physical_core_color(pv, colors, coord, z_coord, structure, index)
    return colors


def _mesh_cell_centers(display_mesh) -> np.ndarray | None:
    try:
        faces = np.asarray(display_mesh.faces.reshape((-1, 4))[:, 1:4], dtype=np.int64)
        points = np.asarray(display_mesh.points, dtype=np.float32)
        return points[faces].mean(axis=1)
    except Exception:
        return None


def _physical_core_fallback_rgba(pv, structures: list) -> np.ndarray:
    color_index = max(len(structures) - 1, 0)
    structure = structures[color_index] if structures else {}
    rgb = _structure_render_rgb(pv, structure, color_index)
    return np.array([*rgb, OPAQUE_ALPHA], dtype=np.uint8)


def _structure_render_rgb(pv, structure: dict, index: int) -> np.ndarray:
    color = str(structure.get("color") or REGION_RENDER_COLORS[index % len(REGION_RENDER_COLORS)])
    return np.rint(np.asarray(pv.Color(color).float_rgb, dtype=float) * 255.0).astype(np.uint8)


def _physical_core_xy_coordinate(centers: np.ndarray, bounds: tuple) -> np.ndarray:
    center_x = (bounds[0] + bounds[1]) * 0.5
    center_y = (bounds[2] + bounds[3]) * 0.5
    return np.maximum(np.abs(centers[:, 0] - center_x), np.abs(centers[:, 1] - center_y))


def _paint_physical_core_coating_colors(pv, colors: np.ndarray, coord: np.ndarray, structures: list) -> None:
    for index, structure in enumerate(structures):
        start = float(structure.get(CORE_LAYER_RANGE_FROM_KEY, 0.0) or 0.0)
        end = float(structure.get(CORE_LAYER_RANGE_TO_KEY, 0.0) or 0.0)
        mask = (coord >= start) & (coord <= end)
        if np.any(mask):
            colors[mask, :3] = _structure_render_rgb(pv, structure, index)


def _paint_physical_core_color(pv, colors: np.ndarray, coord: np.ndarray, z_coord: np.ndarray, structure: dict, index: int) -> None:
    start = float(structure.get(CORE_LAYER_RANGE_FROM_KEY, 0.0) or 0.0)
    end = float(structure.get(CORE_LAYER_RANGE_TO_KEY, 0.0) or 0.0)
    height = float(structure.get(CORE_LAYER_HEIGHT_Z_KEY, 0.0) or 0.0)
    mask = (coord >= start) & (coord <= end) & (z_coord <= height * 0.5)
    if np.any(mask):
        colors[mask, :3] = _structure_render_rgb(pv, structure, index)


def _paint_physical_core_box_colors(pv, colors: np.ndarray, centers: np.ndarray, structures: list) -> None:
    indices = list(range(len(structures)))
    for index, structure in core_layer_volume_priority_items(indices, structures):
        mask = _physical_core_volume_mask(centers, structure, "")
        if bool(structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY, False)):
            mask &= ~_physical_core_volume_mask(centers, structure, "subtract_")
        if np.any(mask):
            colors[mask, :3] = _structure_render_rgb(pv, structure, index)


def _paint_fusion_volume_colors(pv, colors: np.ndarray, centers: np.ndarray, structures: list) -> None:
    for index, structure in enumerate(structures):
        mask = _physical_core_volume_mask(centers, structure, "")
        if np.any(mask):
            colors[mask, :3] = _structure_render_rgb(pv, structure, index)


def _physical_core_volume_mask(points: np.ndarray, structure: dict, prefix: str) -> np.ndarray:
    shape = _physical_core_volume_shape(structure, prefix)
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        return _physical_core_cylinder_mask(points, structure, prefix)
    if shape == CORE_LAYER_VOLUME_SPHERE:
        return _physical_core_sphere_mask(points, structure, prefix)
    return _physical_core_box_mask(points, structure, prefix)


def _physical_core_box_mask(points: np.ndarray, structure: dict, prefix: str) -> np.ndarray:
    center = np.asarray(_physical_box_center(structure, prefix), dtype=np.float32)
    size = np.asarray(_physical_box_size(structure, prefix), dtype=np.float32)
    tolerance = _physical_box_render_tolerance(size)
    return np.all(np.abs(points - center) <= ((size * 0.5) + tolerance), axis=1)


def _physical_core_cylinder_mask(points: np.ndarray, structure: dict, prefix: str) -> np.ndarray:
    center = np.asarray(_physical_box_center(structure, prefix), dtype=np.float32)
    radius = _physical_radius(structure, prefix)
    height = float(structure.get(f"{prefix}{CORE_LAYER_HEIGHT_KEY}", 0.0) or 0.0)
    radial = np.sqrt((points[:, 0] - center[0]) ** 2 + (points[:, 1] - center[1]) ** 2)
    tolerance = _physical_box_render_tolerance(np.asarray([radius * 2.0, height]))
    return (radial <= radius + tolerance) & (np.abs(points[:, 2] - center[2]) <= (height * 0.5) + tolerance)


def _physical_core_sphere_mask(points: np.ndarray, structure: dict, prefix: str) -> np.ndarray:
    center = np.asarray(_physical_box_center(structure, prefix), dtype=np.float32)
    radius = _physical_radius(structure, prefix)
    tolerance = _physical_box_render_tolerance(np.asarray([radius * 2.0]))
    return np.linalg.norm(points - center, axis=1) <= radius + tolerance


def _physical_core_volume_shape(structure: dict, prefix: str) -> str:
    key = CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY if prefix else CORE_LAYER_VOLUME_SHAPE_KEY
    value = str(structure.get(key, CORE_LAYER_VOLUME_BOX) or CORE_LAYER_VOLUME_BOX)
    shapes = {CORE_LAYER_VOLUME_BOX, CORE_LAYER_VOLUME_CYLINDER, CORE_LAYER_VOLUME_SPHERE}
    return value if value in shapes else CORE_LAYER_VOLUME_BOX


def _physical_radius(structure: dict, prefix: str) -> float:
    return float(structure.get(f"{prefix}{CORE_LAYER_LENGTH_X_KEY}", 0.0) or 0.0) * 0.5


def _physical_box_render_tolerance(size: np.ndarray) -> float:
    span = float(np.max(np.maximum(size, 0.0))) if size.size else 0.0
    return max(span * CORE_LAYER_RENDER_BOX_TOLERANCE_RATIO, CORE_LAYER_RENDER_BOX_TOLERANCE_MIN)


def _physical_box_center(structure: dict, prefix: str) -> tuple[float, float, float]:
    return tuple(float(structure.get(f"{prefix}{key}", 0.0) or 0.0) for key in _center_keys())


def _physical_box_size(structure: dict, prefix: str) -> tuple[float, float, float]:
    return tuple(float(structure.get(f"{prefix}{key}", 0.0) or 0.0) for key in _size_keys())


def _center_keys() -> tuple[str, str, str]:
    return (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)


def _size_keys() -> tuple[str, str, str]:
    return (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)


class RenderScalarMixin(RenderScalarSettingsMixin):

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
                logger.warning('Failed to configure direct RGBA scalar mapping', exc_info=True)

        @staticmethod
        def _set_direct_rgba_colors(mesh, colors: np.ndarray, *, point_data: bool) -> None:
            import vtk

            numpy_to_vtk = getattr(importlib.import_module("vtk.util.numpy_support"), "numpy_to_vtk")

            actor = mesh.actor
            mapper = actor.GetMapper()
            dataset = mapper.GetInput()
            target = dataset.GetPointData() if point_data else dataset.GetCellData()
            if isinstance(colors, vtk.vtkDataArray):
                array = colors
            else:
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

        def _set_direct_cell_rgba_colors(self, mesh, colors: np.ndarray) -> None:
            self._set_direct_rgba_colors(mesh, colors, point_data=False)
            try:
                prop = mesh.actor.GetProperty()
                prop.SetOpacity(self._actor_material_opacity_ratio(mesh.actor))
            except Exception:
                logger.warning('Failed to apply scalar mesh opacity', exc_info=True)

        def _apply_scalar_overlay_colors(self, mesh, display_mesh) -> bool:
            try:
                scalar_values, vmin, vmax = self._cached_gradient_values_for_vertices(display_mesh)
                if scalar_values.size == 0 or not np.isfinite(scalar_values).any():
                    return False
                scalar_values = np.nan_to_num(scalar_values.astype(np.float32, copy=False), nan=vmin, posinf=vmax, neginf=vmin)
                colors = self._rgba_from_scalar_values(scalar_values, vmin, vmax, self._active_scalar_cmap())
                self._set_direct_rgba_colors(mesh, colors, point_data=True)
                return True
            except Exception:
                return False

        def _try_fast_scalar_overlay_update(self) -> bool:
            if not self._scalar_overlay_enabled() or not self._gradient_data_available():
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
                request_plotter_render(self.plotter)
                self._refresh_embedded_preview()
                return True
            except Exception:
                return False

        def _region_invisibility(self, region: dict) -> int:
            if "invisibility" in region:
                return max(0, min(100, int(region.get("invisibility", 0))))
            if bool(region.get("hidden", False)):
                return 100
            if bool(region.get("transparent", False)):
                return 70
            return 0

        def _region_overlay_for_display(self: "RenderModelHost") -> dict | None:
            overlay = getattr(self.current_model, "overlay_info", None)
            if self.current_model is None:
                overlay = getattr(self, "current_import_overlay_info", None)
            if not isinstance(overlay, dict) or overlay.get("mode") != "regions":
                return None
            regions = overlay.get("regions", [])
            if not regions:
                return None
            return overlay

        def _sequential_overlay_for_display(self: "RenderModelHost") -> dict | None:
            overlay = getattr(self.current_model, "overlay_info", None)
            if not isinstance(overlay, dict) or overlay.get("mode") not in FUSION_RESULT_MODES:
                return None
            structures = overlay.get("structures", [])
            if not structures:
                return None
            return overlay

        def _physical_core_material_overlay_active(self) -> bool:
            overlay = self._sequential_overlay_for_display()
            return bool(overlay is not None and _is_physical_core_overlay(overlay))

        def _apply_physical_core_material_colors(self, mesh, display_mesh) -> bool:
            overlay = self._sequential_overlay_for_display()
            if overlay is None or not _is_physical_core_overlay(overlay):
                return False
            centers = _mesh_cell_centers(display_mesh)
            if centers is None:
                return False
            import pyvista as pv

            face_count = int(mesh.ncells)
            colors = _physical_core_overlay_colors(
                pv, overlay.get("structures", []), centers, display_mesh.bounds, face_count,
                fusion_sequence=overlay.get(FUSION_VOLUME_ORDER_KEY) is True,
            )
            self._set_direct_cell_rgba_colors(mesh, colors)
            return True

        def _add_region_actor_meshes(self, display_mesh) -> bool:
            self.current_region_vedo_meshes = []
            self.current_region_mesh_actors = []
            overlay = self._region_overlay_for_display()
            designer_render = bool(getattr(self, "designer_render_enabled", False))
            if overlay is None or self._scalar_overlay_enabled():
                return False
            regions = overlay.get("regions", [])
            if not designer_render and not any(self._region_invisibility(region) > 0 for region in regions):
                return False
            try:
                import pyvista as pv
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
                    prepared = getattr(self, "_prepared_region_parts", None)
                    part = prepared[index] if prepared is not None else display_mesh.extract_cells(cells).extract_surface(algorithm="dataset_surface").triangulate().clean()
                    if part.n_points <= 0 or part.n_cells <= 0:
                        continue
                    if not overlay.get(IMPORT_PREVIEW_PRESERVE_COLORS_KEY, False):
                        color = selected_region_highlight_color(color, index, self, pv)
                    region_mesh = create_render_mesh(part, color, opacity)
                    self._style_main_mesh_actor(region_mesh.actor, opacity)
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
                    logger.debug('Failed scalar render cleanup failed', exc_info=True)
                return False

        def _apply_region_cell_colors(self, mesh) -> bool:
            prepared = getattr(self, "_prepared_cell_colors", None)
            if prepared is not None:
                self._set_direct_cell_rgba_colors(mesh, prepared)
                return True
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
                    self._apply_region_subregion_cell_colors(colors, region, face_count, pv)
                    if not overlay.get(IMPORT_PREVIEW_PRESERVE_COLORS_KEY, False):
                        apply_selected_region_highlight(colors, start, end, index, self)
                self._set_direct_cell_rgba_colors(mesh, colors)
                return True
            except Exception:
                return False

        def _apply_region_subregion_cell_colors(self, colors, region: dict, face_count: int, pv) -> None:
            subregions = region.get(MULTIPLE_REGION_SUBREGIONS_KEY, [])
            if not isinstance(subregions, list):
                return
            for subregion in subregions:
                indices = self._valid_subregion_face_indices(subregion, face_count)
                if indices.size == 0:
                    continue
                color = str(subregion.get("color", ""))
                if not color:
                    continue
                rgb = np.rint(np.asarray(pv.Color(color).float_rgb, dtype=float) * 255.0).astype(np.uint8)
                colors[indices, :3] = rgb

        @staticmethod
        def _valid_subregion_face_indices(subregion: dict, face_count: int) -> np.ndarray:
            values = subregion.get(MULTIPLE_REGION_FACE_INDICES_KEY, [])
            try:
                indices = np.asarray(values, dtype=np.int64)
            except (TypeError, ValueError):
                return np.asarray([], dtype=np.int64)
            return indices[(indices >= 0) & (indices < int(face_count))]

        def _apply_sequential_structure_cell_colors(self, mesh, display_mesh) -> bool:
            prepared = getattr(self, "_prepared_cell_colors", None)
            if prepared is not None and prepared.GetNumberOfTuples() == mesh.ncells:
                self._set_direct_cell_rgba_colors(mesh, prepared)
                return True
            overlay = self._sequential_overlay_for_display()
            if overlay is None:
                return False
            structures = overlay.get("structures", [])
            try:
                import pyvista as pv

                face_count = int(mesh.ncells)
                bounds = display_mesh.bounds
                if _is_physical_core_overlay(overlay):
                    return self._apply_physical_core_material_colors(mesh, display_mesh)
                centers = _mesh_cell_centers(display_mesh)
                if centers is None:
                    return False
                lengths = [bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4]]
                coordinate = build_merge_coordinate(
                    str(overlay.get("axis", "Z")),
                    centers[:, 0] - bounds[0],
                    centers[:, 1] - bounds[2],
                    centers[:, 2] - bounds[4],
                    lengths,
                )
                coord = coordinate.values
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
                self._set_direct_cell_rgba_colors(mesh, colors)
                return True
            except Exception:
                return False

        def _add_merge_region_overlay(self) -> None:
            overlay = getattr(self.current_model, "overlay_info", None)
            if not overlay:
                return
            import pyvista as pv

            bounds = self.current_mesh.bounds
            axis = normalized_merge_axis_label(str(overlay.get("axis", "Z")))
            boundaries = overlay.get("boundaries", [])
            palette = ["#D96C6C", "#D9A44C", "#67A86B", "#5F8FD8", "#8B74CC"]
            if _is_physical_core_overlay(overlay):
                self._add_physical_core_layer_guides(pv, bounds, overlay.get("structures", []), palette)
                return
            if axis in {CORE_LAYER_CARTESIAN, CORE_LAYER_CYLINDRICAL, CORE_LAYER_SPHERICAL}:
                self._add_core_layer_boundary_guides(pv, bounds, axis, boundaries, palette)
                return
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
                    logger.warning('Failed to add layer boundary guide', exc_info=True)

        def _add_core_layer_boundary_guides(self, pv, bounds, axis: str, boundaries: list, palette: list[str]) -> None:
            for index, boundary in enumerate(boundaries):
                color = palette[index % len(palette)]
                guide = self._core_layer_boundary_guide(pv, bounds, axis, float(boundary))
                if guide is None:
                    continue
                try:
                    self.plotter.add_mesh(guide, color=color, opacity=0.12, lighting=False, pickable=False, style="wireframe", line_width=1.5)
                except Exception:
                    logger.warning('Failed to add core layer boundary guide', exc_info=True)

        def _core_layer_boundary_guide(self, pv, bounds, axis: str, boundary: float):
            center = ((bounds[0] + bounds[1]) * 0.5, (bounds[2] + bounds[3]) * 0.5, (bounds[4] + bounds[5]) * 0.5)
            half = ((bounds[1] - bounds[0]) * 0.5, (bounds[3] - bounds[2]) * 0.5, (bounds[5] - bounds[4]) * 0.5)
            if axis == CORE_LAYER_CARTESIAN:
                return pv.Box(bounds=_scaled_xy_box_bounds(center, half, boundary))
            if axis == CORE_LAYER_CYLINDRICAL:
                radius = max(float(np.linalg.norm(np.asarray(half[:2], dtype=np.float32))) * boundary, 1e-6)
                return pv.Cylinder(center=center, direction=(0, 0, 1), radius=radius, height=max(half[2] * 2.0, 1e-6), resolution=48)
            radius = max(float(np.linalg.norm(np.asarray(half, dtype=np.float32))) * boundary, 1e-6)
            return pv.Sphere(radius=radius, center=center, theta_resolution=32, phi_resolution=16)

        def _add_physical_core_layer_guides(self, pv, bounds, structures: list, palette: list[str]) -> None:
            center = ((bounds[0] + bounds[1]) * 0.5, (bounds[2] + bounds[3]) * 0.5, (bounds[4] + bounds[5]) * 0.5)
            for index, structure in enumerate(structures):
                guide = self._physical_core_layer_guide(pv, center, bounds, structure)
                color = palette[index % len(palette)]
                try:
                    self.plotter.add_mesh(guide, color=color, opacity=0.12, lighting=False, pickable=False, style="wireframe", line_width=1.5)
                except Exception:
                    logger.warning('Failed to add physical core layer guide', exc_info=True)

        def _physical_core_layer_guide(self, pv, center, bounds, structure: dict):
            if CORE_LAYER_CENTER_X_KEY in structure:
                return pv.Box(bounds=_physical_box_bounds(structure))
            return pv.Box(bounds=_physical_xy_box_bounds(center, structure.get(CORE_LAYER_RANGE_TO_KEY, 0.0), structure.get(CORE_LAYER_HEIGHT_Z_KEY, bounds[5] - bounds[4])))

        def _clear_gradient_overlays(self) -> None:
            return

        def _refresh_embedded_preview(self: "RenderViewportHost") -> None:
            widget = getattr(self, "preview_vtk_widget", None)
            if widget is None:
                return
            try:
                widget.update()
            except RuntimeError:
                logger.debug('Preview widget was deleted before update', exc_info=True)
            except Exception:
                logger.warning('Unexpected preview update failure', exc_info=True)

        def _gradient_data_available(self, mode: str | None = None) -> bool:
            if self.current_model is None:
                return False
            active_mode = mode or self._active_scalar_overlay_mode()
            if active_mode == "csa":
                return self._csa_data_available()
            field, _label = self._active_scalar_field(active_mode)
            if field is None and self._cad_region_scalar_fallback_available(active_mode):
                return True
            if isinstance(field, np.ndarray):
                if field.size == 0 or not bool(np.isfinite(field).any()):
                    return False
                if field.ndim == 1:
                    if len(field) != len(getattr(self.current_model, "vertices", [])):
                        return False
                    return (
                        active_mode == "field"
                        or self._cad_scalar_context_active()
                        or bool(np.isfinite(field).any())
                    )
                if field.ndim == 3:
                    return (
                        active_mode == "field"
                        or self._cad_scalar_context_active()
                        or bool(np.isfinite(field).any())
                    )
                return False
            if np.isscalar(field):
                try:
                    return active_mode == "field" or self._cad_scalar_context_active() or np.isfinite(float(field))
                except (TypeError, ValueError):
                    return False
            return False

        @staticmethod
        def _scalar_field_has_variation(field: np.ndarray, eps: float = 1e-9) -> bool:
            values = np.asarray(field, dtype=np.float32)
            finite = values[np.isfinite(values)]
            if finite.size == 0:
                return False
            return float(np.max(finite) - np.min(finite)) > eps

        def _active_scalar_field(self, mode: str | None = None):
            active_mode = mode or self._active_scalar_overlay_mode()
            if self.current_model is None:
                return None, None
            if active_mode == "csa":
                return None, "Cross-Sectional Area"
            if active_mode == "field":
                field = getattr(self.current_model, "field_view_field", None)
                label = getattr(self.current_model, "field_view_label", None)
                if field is not None:
                    return field, label or "Field"
                if self._region_invisibility_field_available():
                    return None, "Region Index"
                field = getattr(self.current_model, "visualization_field", None)
                label = getattr(self.current_model, "visualization_label", None)
                return field, label or "Field"
            field = getattr(self.current_model, "visualization_field", None)
            label = getattr(self.current_model, "visualization_label", None)
            if self._gradient_uses_uniform_density():
                uniform_density = self._uniform_density_fallback_scalar()
                if uniform_density is not None:
                    return uniform_density, "Density"
            if field is None:
                uniform_density = self._uniform_density_fallback_scalar()
                if uniform_density is not None:
                    return uniform_density, "Density"
            if field is None and self._cad_scalar_context_active():
                fallback_field = getattr(self.current_model, "field_view_field", None)
                fallback_label = getattr(self.current_model, "field_view_label", None)
                if fallback_field is not None:
                    return fallback_field, fallback_label or "CAD Scalar"
                if self._region_invisibility_field_available():
                    return None, "Region Index"
            return field, label or "Gradient"

        def _gradient_uses_uniform_density(self) -> bool:
            if getattr(self, "current_mode", "") != "Normal":
                return False
            thickness = getattr(self.current_model, "thickness_field", None)
            if thickness is None:
                return False
            if np.isscalar(thickness):
                return True
            values = np.asarray(thickness, dtype=np.float32)
            if values.size == 0:
                return False
            finite = values[np.isfinite(values)]
            if finite.size <= 1:
                return True
            return (float(np.max(finite) - np.min(finite)) <= 1e-9)

        def _uniform_density_fallback_scalar(self) -> float | None:
            stats = getattr(self.current_model, "stats", None)
            density = getattr(stats, "relative_density", None)
            try:
                if np.isscalar(density):
                    return float(density) * 100.0
            except (TypeError, ValueError):
                return None
            return None

        def _cad_scalar_context_active(self) -> bool:
            if self.current_model is None:
                return False
            if getattr(self, "current_main_tab", "") == "cad":
                return True
            if getattr(self, "current_mode", "") in {"Region Studio", "Contacts"}:
                return True
            overlay = getattr(self.current_model, "overlay_info", None)
            return isinstance(overlay, dict) and str(overlay.get("mode", "")).startswith("region")

        def _cad_region_scalar_fallback_available(self, active_mode: str) -> bool:
            if active_mode == "field":
                return self._region_invisibility_field_available()
            return self._cad_scalar_context_active() and self._region_invisibility_field_available()

        def _region_invisibility_field_available(self) -> bool:
            overlay = self._region_overlay_for_display()
            if overlay is None:
                return False
            return bool(overlay.get("regions"))

        def _make_scalar_field_cache_key(
            self, display_mesh, mode: str | None = None
        ) -> tuple[int, int, int, int, int, str]:
            active_mode = mode or self._active_scalar_overlay_mode()
            field, _label = self._active_scalar_field(active_mode)
            overlay = getattr(self.current_model, "overlay_info", None)
            return (
                id(self.current_model),
                id(field),
                id(overlay),
                id(display_mesh),
                int(getattr(display_mesh, "n_points", 0) or 0),
                active_mode,
            )
