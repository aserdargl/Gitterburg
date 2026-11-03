"""Scalar-overlay display settings and menu controls."""

from __future__ import annotations

import logging

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QWidget, QWidgetAction

from ui_components.compact_button_tooltips import set_color_swatch_purpose
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.render_style_constants import (
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_FONT_SIZE_MAX,
    SCALAR_BAR_FONT_SIZE_MIN,
    SCALAR_BAR_TEXT_COLORS,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_COLOR_SWATCHES,
    SURFACE_MESH_EDGE_OPACITY,
)
from ui_components.scalar_bar_typography_menu import add_scalar_bar_typography_actions
from ui_components.scalar_bar_state import request_scalar_bar_state_save


logger = logging.getLogger(__name__)


class RenderScalarSettingsMixin:
    """Own scalar-bar styling and display settings interactions."""

    def _apply_scalar_bar_font_style(self, scalarbar) -> None:
        font_size = int(getattr(self, "scalar_bar_font_size", 10) or 10)
        title_font_size = int(getattr(self, "scalar_bar_title_font_size", font_size) or font_size)
        font_family = str(getattr(self, "scalar_bar_font_family", "times") or "times").lower()
        text_color = self._scalar_bar_text_color_rgb()
        is_bold = bool(getattr(self, "scalar_bar_text_bold", False))
        is_italic = bool(getattr(self, "scalar_bar_text_italic", False))
        text_prop = scalarbar.GetLabelTextProperty()
        text_prop.SetColor(*text_color)
        text_prop.SetFontSize(max(SCALAR_BAR_FONT_SIZE_MIN, min(SCALAR_BAR_FONT_SIZE_MAX, font_size)))
        self._apply_scalar_bar_font(text_prop, font_family)
        text_prop.BoldOn() if is_bold else text_prop.BoldOff()
        text_prop.ItalicOn() if is_italic else text_prop.ItalicOff()
        text_prop.ShadowOff()
        title_prop = scalarbar.GetTitleTextProperty()
        title_prop.SetColor(*text_color)
        title_prop.SetFontSize(max(SCALAR_BAR_FONT_SIZE_MIN, min(SCALAR_BAR_FONT_SIZE_MAX, title_font_size)))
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
                logger.debug('Custom scalar-bar font unavailable; using built-in font', exc_info=True)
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
        add_scalar_bar_typography_actions(self, menu)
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
            set_color_swatch_purpose(button, "mesh line", color)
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
        slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(int(getattr(self, "surface_mesh_edge_opacity", SURFACE_MESH_EDGE_OPACITY)))
        slider.valueChanged.connect(self._set_surface_mesh_edge_opacity)
        layout.addWidget(slider)
        return widget

    def _set_surface_mesh_edge_color(self, color: str) -> None:
        selected = QColor(str(color))
        self.surface_mesh_edge_color = selected.name() if selected.isValid() else SURFACE_MESH_EDGE_COLOR
        self._sync_fixed_display_opacity_controls()
        self._style_current_surface_mesh_actors()

    def _set_surface_mesh_edge_opacity(self, opacity: int) -> None:
        self.surface_mesh_edge_opacity = max(0, min(100, int(opacity)))
        self._sync_fixed_display_opacity_controls()
        self._style_current_surface_mesh_actors()

    def _sync_fixed_display_opacity_controls(self) -> None:
        sync_controls = getattr(self, "_sync_display_opacity_controls", None)
        if callable(sync_controls):
            sync_controls()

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
        request_scalar_bar_state_save(self)
        self._update_scalar_palette_button_state()
        self._refresh_scalar_overlay_after_settings_change()

    def _set_scalar_bar_font_family(self, family: str) -> None:
        available_keys = {key for key, _label, _files in SCALAR_BAR_FONT_OPTIONS}
        self.scalar_bar_font_family = family if family in available_keys else "times"
        request_scalar_bar_state_save(self)
        self._refresh_scalar_overlay_after_settings_change()

    def _set_scalar_bar_font_size(self, size: int) -> None:
        size = max(SCALAR_BAR_FONT_SIZE_MIN, min(SCALAR_BAR_FONT_SIZE_MAX, int(size)))
        self.scalar_bar_font_size = size
        self.scalar_bar_title_font_size = size
        request_scalar_bar_state_save(self)
        self._refresh_scalar_overlay_after_settings_change()

    def _set_scalar_bar_text_color(self, color: str) -> None:
        self.scalar_bar_text_color = str(color)
        request_scalar_bar_state_save(self)
        self._refresh_scalar_overlay_after_settings_change()

    def _set_scalar_bar_text_bold(self, checked: bool) -> None:
        self.scalar_bar_text_bold = bool(checked)
        request_scalar_bar_state_save(self)
        self._refresh_scalar_overlay_after_settings_change()

    def _set_scalar_bar_text_italic(self, checked: bool) -> None:
        self.scalar_bar_text_italic = bool(checked)
        request_scalar_bar_state_save(self)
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
