import importlib

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider, QWidget, QWidgetAction

from services.core_layer_geometry import core_layer_volume_priority_items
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
)
from services.multiple_design_constants import (
    MULTIPLE_REGION_FACE_INDICES_KEY,
    MULTIPLE_REGION_SUBREGIONS_KEY,
)
from services.multiple_selection_highlight import apply_selected_region_highlight, selected_region_highlight_color
from ui_components.render_style_constants import (
    REGION_RENDER_COLORS,
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_TEXT_COLORS,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_COLOR_SWATCHES,
    SURFACE_MESH_EDGE_OPACITY,
)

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


def _physical_core_overlay_colors(pv, structures: list, centers: np.ndarray, bounds: tuple, face_count: int) -> np.ndarray:
    colors = np.zeros((face_count, 4), dtype=np.uint8)
    colors[:, :] = _physical_core_fallback_rgba(pv, structures)
    if any(CORE_LAYER_CENTER_X_KEY in structure for structure in structures):
        _paint_physical_core_box_colors(pv, colors, centers, structures)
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


class RenderScalarMixin:
        def _apply_scalar_bar_font_style(self, scalarbar) -> None:
            font_size = int(getattr(self, "scalar_bar_font_size", 10) or 10)
            title_font_size = int(getattr(self, "scalar_bar_title_font_size", font_size) or font_size)
            font_family = str(getattr(self, "scalar_bar_font_family", "times") or "times").lower()
            text_color = self._scalar_bar_text_color_rgb()
            is_bold = bool(getattr(self, "scalar_bar_text_bold", False))
            is_italic = bool(getattr(self, "scalar_bar_text_italic", False))
            text_prop = scalarbar.GetLabelTextProperty()
            text_prop.SetColor(*text_color)
            text_prop.SetFontSize(max(8, min(14, font_size)))
            self._apply_scalar_bar_font(text_prop, font_family)
            text_prop.BoldOn() if is_bold else text_prop.BoldOff()
            text_prop.ItalicOn() if is_italic else text_prop.ItalicOff()
            text_prop.ShadowOff()
            title_prop = scalarbar.GetTitleTextProperty()
            title_prop.SetColor(*text_color)
            title_prop.SetFontSize(max(8, min(14, title_font_size)))
            self._apply_scalar_bar_font(title_prop, font_family)
            title_prop.BoldOn() if is_bold else title_prop.BoldOff()
            title_prop.ItalicOn() if is_italic else title_prop.ItalicOff()
            title_prop.ShadowOff()

        def _apply_scalar_bar_font(self, text_prop, font_key: str) -> None:
            key = str(font_key or "times").lower()
            font_file = self._scalar_bar_font_file(key)
            if font_file is not None:
                try:
                    text_prop.SetFontFamilyToFile()
                    text_prop.SetFontFile(str(font_file))
                    return
                except Exception:
                    pass
            if key in {"arial", "calibri", "segoe"}:
                text_prop.SetFontFamilyToArial()
            elif key in {"courier", "consolas"}:
                text_prop.SetFontFamilyToCourier()
            else:
                text_prop.SetFontFamilyToTimes()

        @staticmethod
        def _scalar_bar_font_file(font_key: str) -> Path | None:
            candidates = dict((key, files) for key, _label, files in SCALAR_BAR_FONT_OPTIONS).get(font_key)
            if not candidates:
                return None
            font_dirs = [
                Path("C:/Windows/Fonts"),
                Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
            ]
            for font_dir in font_dirs:
                for name in candidates:
                    path = font_dir / name
                    if path.exists():
                        return path
            return None

        def _scalar_bar_text_color_rgb(self) -> tuple[float, float, float]:
            color = str(getattr(self, "scalar_bar_text_color", "#2A2A2A") or "#2A2A2A").strip()
            if not color.startswith("#"):
                color = dict((key, value) for key, _label, value in SCALAR_BAR_TEXT_COLORS).get(color, "#2A2A2A")
            raw = color.lstrip("#")
            try:
                return (
                    int(raw[0:2], 16) / 255.0,
                    int(raw[2:4], 16) / 255.0,
                    int(raw[4:6], 16) / 255.0,
                )
            except Exception:
                return (0.16, 0.17, 0.18)

        def _engineering_gradient_cmap(self) -> list[str]:
            mode = str(getattr(self, "scalar_palette_mode", "smooth") or "smooth")
            if mode == "thermal":
                colors = self._interpolated_palette(["#2446A6", "#3F8FC5", "#D9D06A", "#E9862A", "#C62828"], 256)
            elif mode == "sharp":
                colors = self._interpolated_palette(["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"], 16)
            else:
                colors = self._interpolated_palette(["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"], 256)
            return colors

        def _field_view_cmap(self) -> list[str]:
            return self._interpolated_palette(["#2446A6", "#1AA3A3", "#4CAF50", "#FDD835", "#EF6C00", "#C62828"], 256)

        def _active_scalar_cmap(self) -> list[str]:
            if bool(getattr(self, "field_view_enabled", False)):
                return self._field_view_cmap()
            return self._engineering_gradient_cmap()

        def _active_scalar_overlay_mode(self) -> str:
            if bool(getattr(self, "field_view_enabled", False)):
                return "field"
            if bool(getattr(self, "csa_enabled", False)):
                return "csa"
            return "gradient"

        def _active_scalar_overlay_label(self) -> str:
            labels = {"field": "Field", "csa": "CSA", "gradient": "Gradient"}
            return labels.get(self._active_scalar_overlay_mode(), "Gradient")

        @staticmethod
        def _interpolated_palette(colors: list[str], count: int) -> list[str]:
            if count <= len(colors):
                return list(colors)
            rgb: list[list[float]] = []
            for color in colors:
                raw = str(color).strip().lstrip("#")
                try:
                    rgb.append([int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)])
                except Exception:
                    rgb.append([255, 255, 255])
            stops = np.linspace(0.0, 1.0, len(rgb), dtype=np.float32)
            samples = np.linspace(0.0, 1.0, int(count), dtype=np.float32)
            rgb_array = np.asarray(rgb, dtype=np.float32)
            channels = [
                np.interp(samples, stops, rgb_array[:, channel])
                for channel in range(3)
            ]
            values = np.stack(channels, axis=1)
            return [
                "#{:02X}{:02X}{:02X}".format(
                    int(round(max(0.0, min(255.0, row[0])))),
                    int(round(max(0.0, min(255.0, row[1])))),
                    int(round(max(0.0, min(255.0, row[2])))),
                )
                for row in values
            ]

        def _show_scalar_palette_menu(self, global_pos) -> None:
            menu = QMenu(getattr(self, "gradient_button", None))
            self._add_scalar_palette_actions(menu)
            menu.exec(global_pos)

        def _show_display_scalar_settings_menu(self, global_pos) -> None:
            menu = QMenu(getattr(self, "display_group", None))
            self._add_surface_mesh_edge_actions(menu)
            menu.addSeparator()
            self._add_scalar_palette_actions(menu)
            menu.addSeparator()
            font_menu = menu.addMenu("Font")
            current_family = str(getattr(self, "scalar_bar_font_family", "times") or "times").lower()
            for key, label, _files in SCALAR_BAR_FONT_OPTIONS:
                action = QAction(label, font_menu)
                action.setCheckable(True)
                action.setChecked(key == current_family)
                action.triggered.connect(lambda _checked=False, selected=key: self._set_scalar_bar_font_family(selected))
                font_menu.addAction(action)
            size_menu = menu.addMenu("Font Size")
            current_size = int(getattr(self, "scalar_bar_font_size", 10) or 10)
            for size in (8, 9, 10, 11, 12, 13, 14, 15, 16):
                action = QAction(f"{size} pt", size_menu)
                action.setCheckable(True)
                action.setChecked(size == current_size)
                action.triggered.connect(lambda _checked=False, selected=size: self._set_scalar_bar_font_size(selected))
                size_menu.addAction(action)
            color_menu = menu.addMenu("Text Color")
            current_color = str(getattr(self, "scalar_bar_text_color", "#2A2A2A") or "#2A2A2A")
            for key, label, color in SCALAR_BAR_TEXT_COLORS:
                action = QAction(label, color_menu)
                action.setCheckable(True)
                action.setChecked(current_color in {key, color})
                action.triggered.connect(lambda _checked=False, selected=color: self._set_scalar_bar_text_color(selected))
                color_menu.addAction(action)
            menu.addSeparator()
            bold_action = QAction("Bold", menu)
            bold_action.setCheckable(True)
            bold_action.setChecked(bool(getattr(self, "scalar_bar_text_bold", False)))
            bold_action.triggered.connect(lambda checked: self._set_scalar_bar_text_bold(bool(checked)))
            menu.addAction(bold_action)
            italic_action = QAction("Italic", menu)
            italic_action.setCheckable(True)
            italic_action.setChecked(bool(getattr(self, "scalar_bar_text_italic", False)))
            italic_action.triggered.connect(lambda checked: self._set_scalar_bar_text_italic(bool(checked)))
            menu.addAction(italic_action)
            menu.exec(global_pos)

        def _add_surface_mesh_edge_actions(self, menu: QMenu) -> None:
            action = QWidgetAction(menu)
            action.setDefaultWidget(self._surface_mesh_edge_color_widget(menu))
            menu.addAction(action)
            self._add_surface_mesh_edge_opacity_slider(menu)

        def _surface_mesh_edge_color_widget(self, menu: QMenu) -> QWidget:
            widget = QWidget()
            layout = QGridLayout(widget)
            layout.setContentsMargins(12, 6, 12, 4)
            layout.setHorizontalSpacing(6)
            layout.setVerticalSpacing(5)
            layout.addWidget(QLabel("Mesh Line Color"), 0, 0, 1, 4)
            self._add_surface_mesh_edge_color_swatches(layout, menu)
            return widget

        def _add_surface_mesh_edge_color_swatches(self, layout: QGridLayout, menu: QMenu) -> None:
            for index, color in enumerate(SURFACE_MESH_EDGE_COLOR_SWATCHES):
                button = QPushButton()
                button.setFixedSize(22, 18)
                button.setStyleSheet(self._surface_mesh_edge_swatch_style(color))
                button.clicked.connect(lambda _checked=False, value=color: self._choose_surface_mesh_edge_swatch(value, menu))
                layout.addWidget(button, 1 + index // 4, index % 4)

        def _surface_mesh_edge_swatch_style(self, color: str) -> str:
            border = "#111827" if color == str(getattr(self, "surface_mesh_edge_color", "")) else "#CBD5E1"
            return f"QPushButton {{ background: {color}; border: 1px solid {border}; border-radius: 4px; }}"

        def _choose_surface_mesh_edge_swatch(self, color: str, menu: QMenu) -> None:
            self._set_surface_mesh_edge_color(color)
            menu.close()

        def _add_surface_mesh_edge_opacity_slider(self, menu: QMenu) -> None:
            action = QWidgetAction(menu)
            widget = self._surface_mesh_edge_opacity_widget()
            action.setDefaultWidget(widget)
            menu.addAction(action)

        def _surface_mesh_edge_opacity_widget(self) -> QWidget:
            widget = QWidget()
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(12, 4, 12, 4)
            layout.addWidget(QLabel("Mesh Line Opacity"))
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(int(getattr(self, "surface_mesh_edge_opacity", SURFACE_MESH_EDGE_OPACITY)))
            slider.valueChanged.connect(self._set_surface_mesh_edge_opacity)
            layout.addWidget(slider)
            return widget

        def _set_surface_mesh_edge_color(self, color: str) -> None:
            selected = QColor(str(color))
            self.surface_mesh_edge_color = selected.name() if selected.isValid() else SURFACE_MESH_EDGE_COLOR
            self._style_current_surface_mesh_actors()

        def _set_surface_mesh_edge_opacity(self, opacity: int) -> None:
            self.surface_mesh_edge_opacity = max(0, min(100, int(opacity)))
            self._style_current_surface_mesh_actors()

        def _add_scalar_palette_actions(self, menu: QMenu) -> None:
            options = [
                ("smooth", "Smooth"),
                ("sharp", "Stepped"),
                ("thermal", "Thermal"),
            ]
            current = str(getattr(self, "scalar_palette_mode", "smooth") or "smooth")
            for key, label in options:
                action = QAction(label, menu)
                action.setCheckable(True)
                action.setChecked(key == current)
                action.triggered.connect(lambda _checked=False, selected=key: self._set_scalar_palette_mode(selected))
                menu.addAction(action)

        def _set_scalar_palette_mode(self, mode: str) -> None:
            if mode not in {"smooth", "sharp", "thermal"}:
                mode = "smooth"
            self.scalar_palette_mode = mode
            self._update_scalar_palette_button_state()
            self._refresh_scalar_overlay_after_settings_change()

        def _set_scalar_bar_font_family(self, family: str) -> None:
            available_keys = {key for key, _label, _files in SCALAR_BAR_FONT_OPTIONS}
            self.scalar_bar_font_family = family if family in available_keys else "times"
            self._refresh_scalar_overlay_after_settings_change()

        def _set_scalar_bar_font_size(self, size: int) -> None:
            size = max(8, min(16, int(size)))
            self.scalar_bar_font_size = size
            self.scalar_bar_title_font_size = size
            self._refresh_scalar_overlay_after_settings_change()

        def _set_scalar_bar_text_color(self, color: str) -> None:
            self.scalar_bar_text_color = str(color)
            self._refresh_scalar_overlay_after_settings_change()

        def _set_scalar_bar_text_bold(self, checked: bool) -> None:
            self.scalar_bar_text_bold = bool(checked)
            self._refresh_scalar_overlay_after_settings_change()

        def _set_scalar_bar_text_italic(self, checked: bool) -> None:
            self.scalar_bar_text_italic = bool(checked)
            self._refresh_scalar_overlay_after_settings_change()

        def _refresh_scalar_overlay_after_settings_change(self) -> None:
            if self._scalar_overlay_enabled():
                self._scalar_field_cached_key = None
                self._scalar_cell_color_cache_key = None
                if not self._try_fast_scalar_overlay_update():
                    self.apply_render_settings(reset_camera=False)

        def _scalar_overlay_enabled(self) -> bool:
            return any(
                bool(getattr(self, name, False))
                for name in ("gradient_enabled", "csa_enabled", "field_view_enabled")
            )

        def _update_scalar_palette_button_state(self) -> None:
            button = getattr(self, "gradient_palette_button", None)
            if button is None:
                return
            labels = {
                "smooth": "Smooth color bar",
                "sharp": "Stepped color bar",
                "thermal": "Thermal color bar",
            }
            mode = str(getattr(self, "scalar_palette_mode", "smooth") or "smooth")
            button.setText(">")
            button.setToolTip(labels.get(mode, "Smooth color bar"))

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

            numpy_to_vtk = getattr(importlib.import_module("vtk.util.numpy_support"), "numpy_to_vtk")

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

        def _set_direct_cell_rgba_colors(self, mesh, colors: np.ndarray) -> None:
            self._set_direct_rgba_colors(mesh, colors, point_data=False)
            try:
                prop = mesh.actor.GetProperty()
                prop.SetOpacity(1.0)
            except Exception:
                pass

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
                self.plotter.render()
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
            colors = _physical_core_overlay_colors(pv, overlay.get("structures", []), centers, display_mesh.bounds, face_count)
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
                    color = selected_region_highlight_color(color, index, self, pv)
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
                    self._apply_region_subregion_cell_colors(colors, region, face_count, pv)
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
                    pass

        def _add_core_layer_boundary_guides(self, pv, bounds, axis: str, boundaries: list, palette: list[str]) -> None:
            for index, boundary in enumerate(boundaries):
                color = palette[index % len(palette)]
                guide = self._core_layer_boundary_guide(pv, bounds, axis, float(boundary))
                if guide is None:
                    continue
                try:
                    self.plotter.add_mesh(guide, color=color, opacity=0.12, lighting=False, pickable=False, style="wireframe", line_width=1.5)
                except Exception:
                    pass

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
                    pass

        def _physical_core_layer_guide(self, pv, center, bounds, structure: dict):
            if CORE_LAYER_CENTER_X_KEY in structure:
                return pv.Box(bounds=_physical_box_bounds(structure))
            return pv.Box(bounds=_physical_xy_box_bounds(center, structure.get(CORE_LAYER_RANGE_TO_KEY, 0.0), structure.get(CORE_LAYER_HEIGHT_Z_KEY, bounds[5] - bounds[4])))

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

        def _make_scalar_field_cache_key(self, display_mesh) -> tuple[int, int, int, int, int, str]:
            field, _label = self._active_scalar_field()
            overlay = getattr(self.current_model, "overlay_info", None)
            return (
                id(self.current_model),
                id(field),
                id(overlay),
                id(display_mesh),
                int(getattr(display_mesh, "n_points", 0) or 0),
                self._active_scalar_overlay_mode(),
            )
