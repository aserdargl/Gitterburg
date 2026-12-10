
from services.render_scheduler import request_plotter_render

import logging


import numpy as np
from services.model_service_constants import FUSION_RESULT_MODES
from services.window_size_state import bind_window_size_state

from services.file_dialog_history import get_save_file_name

from localization import UI_LABELS
from .button_styles import material_color_button_style, viewport_toolbar_button_style
from .custom_widgets import (
    _compute_display_color,
    _slider_to_azimuth,
    _slider_to_elevation,
    _azimuth_to_slider,
    _elevation_to_slider,
)
from .render_lighting import apply_preview_light_intensities, preview_light_positions
from ui_components.main_window_state_constants import (
    DEFAULT_CURRENT_LIGHTING,
    DEFAULT_CURRENT_TONE,
    DEFAULT_DESIGNER_RENDER_ENABLED,
    DEFAULT_LIGHT_AZIMUTH_DEGREES,
    DEFAULT_LIGHT_ELEVATION_DEGREES,
    DEFAULT_MATERIAL_METALLIC,
    DEFAULT_MATERIAL_ROUGHNESS,
    DEFAULT_SECTION_AXIS,
)
from ui_components.render_style_constants import (
    MATERIAL_OPACITY_DEFAULT,
    MATERIAL_OPACITY_MAX,
    MATERIAL_OPACITY_MIN,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_OPACITY,
)
from constants import (
    VIEWPORT_EXPORT_DIALOG_CANCEL_BUTTON,
    VIEWPORT_EXPORT_DIALOG_CHOICE_CARD_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_BACKGROUND_CHECKBOX_OBJECT_NAME,
    VIEWPORT_EXPORT_FILTER_JPEG,
    VIEWPORT_EXPORT_FILTER_PNG,
    VIEWPORT_EXPORT_FILTER_SVG,
    VIEWPORT_EXPORT_FORMAT_JPEG,
    VIEWPORT_EXPORT_FORMAT_PNG,
    VIEWPORT_EXPORT_FORMAT_SVG,
    VIEWPORT_EXPORT_DIALOG_MAX_WIDTH,
    VIEWPORT_EXPORT_DIALOG_MIN_HEIGHT,
    VIEWPORT_EXPORT_DIALOG_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_TITLE_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_SUBTITLE,
    VIEWPORT_EXPORT_DIALOG_SUBTITLE_OBJECT_NAME,
    VIEWPORT_EXPORT_DIALOG_TITLE,
    VIEWPORT_EXPORT_DIALOG_BODY_MARGIN,
    VIEWPORT_EXPORT_DIALOG_BODY_SPACING,
    VIEWPORT_EXPORT_DIALOG_WIDTH,
    WINDOW_GEOMETRY_KEY_RENDER_EXPORT_DIALOG,
    VIEWPORT_EXPORT_DIALOG_EXPORT_BUTTON,
    VIEWPORT_EXPORT_REMOVE_BACKGROUND_LABEL,
    VIEWPORT_EXPORT_REMOVE_BACKGROUND_TOOLTIP,
    MATERIAL_COLOR_PICKER_TITLE,
    MODEL_COLOR,
)


logger = logging.getLogger(__name__)

class RenderExportMixin:
        def _current_render_control_values(self) -> tuple[int, int, int, int]:
            """Return material and light controls without requiring lazy UI construction."""
            return (
                self._render_control_value("roughness_slider", DEFAULT_MATERIAL_ROUGHNESS),
                self._render_control_value("metallic_slider", DEFAULT_MATERIAL_METALLIC),
                self._render_control_value("light_az_slider", _azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES)),
                self._render_control_value("light_el_slider", _elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES)),
            )

        def _render_control_value(self, name: str, fallback: int) -> int:
            widget = getattr(self, name, None)
            return int(widget.value()) if widget is not None else int(fallback)

        def _update_key_light(self, _=None) -> None:
            if self.key_light is None:
                return
            az = np.radians(_slider_to_azimuth(self.light_az_slider.value()))
            el = np.radians(_slider_to_elevation(self.light_el_slider.value()))
            self.key_light.position = preview_light_positions(float(az), float(el))[0]
            request_plotter_render(self.plotter)

        def _set_light_preset(self, az: float, el: float) -> None:
            self.light_az_slider.setValue(_azimuth_to_slider(az))
            self.light_el_slider.setValue(_elevation_to_slider(el))

        def select_color(self) -> None:
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QColorDialog
            current = QColor(str(getattr(self, "current_color", "#FFFFFF")))
            selected = QColorDialog.getColor(current, self, MATERIAL_COLOR_PICKER_TITLE)
            if not selected.isValid():
                return
            self.current_color = selected.name()
            self._fast_update_color(update_surface_material=False)

        def reset_material_color_to_default(self) -> None:
            """Restore the viewport appearance to the initial program defaults."""
            self._reset_default_material_state()
            self._sync_default_appearance_controls()
            self._refresh_default_display_controls()
            self._render_default_appearance()

        def _reset_default_material_state(self) -> None:
            self.current_color = MODEL_COLOR
            self.current_tone = DEFAULT_CURRENT_TONE
            self.current_lighting = DEFAULT_CURRENT_LIGHTING
            self.designer_render_enabled = DEFAULT_DESIGNER_RENDER_ENABLED
            self.gradient_enabled = False
            self.csa_enabled = False
            self.field_view_enabled = False
            self.section_enabled = False
            self.section_axis = DEFAULT_SECTION_AXIS
            self.material_opacity = MATERIAL_OPACITY_DEFAULT
            self.surface_mesh_edges_enabled = False
            self.surface_mesh_edge_color = SURFACE_MESH_EDGE_COLOR
            self.surface_mesh_edge_opacity = SURFACE_MESH_EDGE_OPACITY

        def _sync_default_appearance_controls(self) -> None:
            self._set_widget_value("tone_slider", DEFAULT_CURRENT_TONE)
            self._set_widget_value("lighting_slider", DEFAULT_CURRENT_LIGHTING)
            self._set_widget_value("roughness_slider", DEFAULT_MATERIAL_ROUGHNESS)
            self._set_widget_value("metallic_slider", DEFAULT_MATERIAL_METALLIC)
            self._set_widget_value("light_az_slider", _azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES))
            self._set_widget_value("light_el_slider", _elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES))
            self._set_widget_value("material_opacity_slider", MATERIAL_OPACITY_DEFAULT)

        def _set_widget_value(self, name: str, value: int) -> None:
            widget = getattr(self, name, None)
            if widget is None:
                return
            widget.blockSignals(True)
            widget.setValue(int(value))
            widget.blockSignals(False)

        def _refresh_default_display_controls(self) -> None:
            self._sync_material_color_controls()
            if hasattr(self, "_refresh_designer_render_controls"):
                self._refresh_designer_render_controls()
            if hasattr(self, "_refresh_section_controls"):
                self._refresh_section_controls()
            if hasattr(self, "_set_scalar_overlay_mode"):
                self._set_scalar_overlay_mode(None)
            self._sync_default_mesh_controls()

        def _sync_default_mesh_controls(self) -> None:
            edge_sync = getattr(self, "_set_surface_mesh_edge_buttons_state", None)
            opacity_sync = getattr(self, "_sync_display_opacity_controls", None)
            if callable(edge_sync):
                edge_sync(False)
            if callable(opacity_sync):
                opacity_sync()

        def _render_default_appearance(self) -> None:
            if getattr(self, "current_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)

        def _current_material_render_color(self) -> str:
            return _compute_display_color(self.current_color, self.current_tone)

        def _sync_material_color_controls(self, render_color: str | None = None) -> None:
            color = render_color or self._current_material_render_color()
            self._sync_dialog_color_button(color)
            self._sync_material_color_button(color)
            sync_swatches = getattr(self, "_sync_material_color_swatches", None)
            if callable(sync_swatches):
                sync_swatches()

        def _sync_dialog_color_button(self, render_color: str) -> None:
            button = getattr(self, "color_pick_button", None)
            if button is None:
                return
            labels = UI_LABELS.get(getattr(self, "current_language", "EN"), UI_LABELS["EN"])
            button.setText(labels.get("color", "Color"))
            button.setStyleSheet(material_color_button_style(render_color))

        def _sync_material_color_button(self, render_color: str) -> None:
            button = getattr(self, "material_color_button", None)
            if button is None:
                return
            labels = UI_LABELS.get(getattr(self, "current_language", "EN"), UI_LABELS["EN"])
            button.setText(labels.get("color", "Color"))
            button.setStyleSheet(viewport_toolbar_button_style(material_color=render_color))

        def on_tone_changed(self, value: int) -> None:
            self.current_tone = value
            self._fast_update_color(update_surface_material=False)

        def on_lighting_changed(self, value: int) -> None:
            self.current_lighting = value
            if self.current_mesh is None:
                return
            if not self._apply_lighting_to_current_scene():
                self.apply_render_settings(reset_camera=False)

        def on_material_opacity_changed(self, value: int) -> None:
            """Apply material opacity to every active surface actor."""
            self.material_opacity = max(MATERIAL_OPACITY_MIN, min(MATERIAL_OPACITY_MAX, int(value)))
            sync_controls = getattr(self, "_sync_display_opacity_controls", None)
            if callable(sync_controls):
                sync_controls()
            self._style_current_surface_mesh_actors()

        def _apply_lighting_to_current_scene(self) -> bool:
            actor_updated = self._apply_lighting_to_current_actors()
            lights_updated = self._apply_lighting_to_current_lights()
            if not actor_updated and not lights_updated:
                return False
            request_plotter_render(self.plotter)
            self._refresh_embedded_preview()
            return True

        def _apply_lighting_to_current_actors(self) -> bool:
            actors = self._current_lighting_actors()
            for actor in actors:
                self._style_main_mesh_actor(actor)
            return bool(actors)

        def _current_lighting_actors(self) -> list:
            actors = []
            actor = getattr(self, "current_mesh_actor", None)
            if actor is not None:
                actors.append(actor)
            actors.extend(actor for actor in getattr(self, "current_region_mesh_actors", []) or [] if actor is not None)
            return actors

        def _apply_lighting_to_current_lights(self) -> bool:
            lights = [getattr(self, "key_light", None)]
            lights.extend(getattr(self, "fill_lights", []) or [])
            return apply_preview_light_intensities(lights, self.current_lighting)

        def _refresh_designer_render_controls(self) -> None:
            button = getattr(self, "designer_render_button", None)
            if button is None:
                return
            active = bool(getattr(self, "designer_render_enabled", False))
            button.blockSignals(True)
            button.setChecked(active)
            button.blockSignals(False)
            if hasattr(self, "_sub_tabs_display_button_style"):
                button.setStyleSheet(self._sub_tabs_display_button_style(active))
            else:
                button.setStyleSheet(self._modern_view_button_style(active))

        def on_designer_render_toggled(self, checked: bool) -> None:
            self.designer_render_enabled = bool(checked)
            self._refresh_designer_render_controls()
            if self.current_mesh is not None:
                self.apply_render_settings(reset_camera=False)

        def _fast_update_color(self, _=None, update_surface_material: bool = True) -> None:
            render_color = self._current_material_render_color()
            self._sync_material_color_controls(render_color)
            cap_actor = getattr(self, "current_section_cap_actor", None)
            if cap_actor is not None:
                self._style_section_cap_actor(cap_actor)
                request_plotter_render(self.plotter)
            if self.current_mesh is None:
                return
            if self._render_export_scalar_overlay_enabled() and self._gradient_data_available():
                self.apply_render_settings(reset_camera=False)
                return
            if self._region_colored_render_active():
                if update_surface_material:
                    self._fast_update_material_surface_without_color()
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
                    logger.warning('Failed to apply mesh render color', exc_info=True)
            for actor in self._current_material_surface_actors():
                self._apply_surface_material_without_color(actor, roughness, metallic)
                actor.GetProperty().SetColor(*rgb)
            request_plotter_render(self.plotter)

        def _render_export_scalar_overlay_enabled(self) -> bool:
            provider = getattr(self, "_scalar_overlay_enabled", None)
            if callable(provider):
                return bool(provider())
            names = ("gradient_enabled", "csa_enabled", "field_view_enabled")
            return any(bool(getattr(self, name, False)) for name in names)

        def _fast_update_material_surface_without_color(self) -> None:
            actors = self._current_material_surface_actors()
            if not actors:
                self.apply_render_settings(reset_camera=False)
                return
            roughness = self.roughness_slider.value() / 100.0
            metallic = self.metallic_slider.value() / 100.0
            for actor in actors:
                self._apply_surface_material_without_color(actor, roughness, metallic)
            request_plotter_render(self.plotter)

        def _current_material_surface_actors(self) -> list:
            actors = []
            actor = getattr(self, "current_mesh_actor", None)
            if actor is not None:
                actors.append(actor)
            actors.extend(actor for actor in getattr(self, "current_region_mesh_actors", []) or [] if actor is not None)
            return actors

        def _apply_surface_material_without_color(self, actor, roughness: float, metallic: float) -> None:
            prop = actor.GetProperty()
            try:
                prop.SetInterpolationToPBR()
            except Exception:
                logger.debug('PBR interpolation is unavailable', exc_info=True)
            prop.SetRoughness(roughness)
            prop.SetMetallic(metallic)

        def _region_colored_render_active(self) -> bool:
            provider = getattr(self, "_region_overlay_for_display", None)
            overlay = provider() if callable(provider) else None
            if overlay is None:
                overlay = getattr(getattr(self, "current_model", None), "overlay_info", None)
            if not isinstance(overlay, dict):
                return False
            if overlay.get("mode") == "regions":
                return bool(overlay.get("regions"))
            return overlay.get("mode") in FUSION_RESULT_MODES and bool(overlay.get("structures"))

        def export_viewport(self, fmt: str, filepath: str, remove_background: bool = False) -> None:
            """Save the current 3-D viewport to a PNG, JPEG or SVG file."""
            render_window = self.plotter.window
            from services.render_export import export_render_window

            export_render_window(
                render_window=render_window,
                filepath=filepath,
                fmt=fmt,
                preserve_camera=True,
                transparent_background=remove_background,
                submit_write=lambda write: self.submit_background(
                    "viewport-export", write,
                    lambda _: self._viewport_export_finished(filepath),
                    lane="viewport-export", latest=False, status="Exporting viewport...",
                ),
            )

        def _viewport_export_finished(self, filepath):
            self.status.setText(f"Exported: {filepath}")
            if hasattr(self, "_show_export_notification"):
                self._show_export_notification(filepath)

        def open_export_dialog(self) -> None:
            """Show format picker then file-save dialog and export the viewport."""
            from PySide6.QtWidgets import (
                QButtonGroup,
                QDialog,
                QDialogButtonBox,
                QFrame,
                QCheckBox,
                QLabel,
                QRadioButton,
                QVBoxLayout,
            )
            from styles import get_export_dialog_stylesheet
            if self.current_mesh is None:
                self.status.setText("Generate a model first before exporting.")
                return
            export_formats = {
                VIEWPORT_EXPORT_FORMAT_PNG: VIEWPORT_EXPORT_FILTER_PNG,
                VIEWPORT_EXPORT_FORMAT_JPEG: VIEWPORT_EXPORT_FILTER_JPEG,
                VIEWPORT_EXPORT_FORMAT_SVG: VIEWPORT_EXPORT_FILTER_SVG,
            }

            dlg = QDialog(self)
            dlg.setWindowIcon(self.export_btn.icon())
            dlg.setObjectName(VIEWPORT_EXPORT_DIALOG_OBJECT_NAME)
            dlg.setWindowTitle(VIEWPORT_EXPORT_DIALOG_TITLE)
            dlg.setFixedWidth(VIEWPORT_EXPORT_DIALOG_WIDTH)
            dlg.setMinimumHeight(VIEWPORT_EXPORT_DIALOG_MIN_HEIGHT)
            dlg.setMaximumWidth(VIEWPORT_EXPORT_DIALOG_MAX_WIDTH)
            bind_window_size_state(dlg, WINDOW_GEOMETRY_KEY_RENDER_EXPORT_DIALOG)
            dlg.setStyleSheet(get_export_dialog_stylesheet(self.ui_theme))
            v = QVBoxLayout(dlg)
            v.setContentsMargins(
                VIEWPORT_EXPORT_DIALOG_BODY_MARGIN,
                VIEWPORT_EXPORT_DIALOG_BODY_MARGIN,
                VIEWPORT_EXPORT_DIALOG_BODY_MARGIN,
                VIEWPORT_EXPORT_DIALOG_BODY_MARGIN,
            )
            v.setSpacing(VIEWPORT_EXPORT_DIALOG_BODY_SPACING)
            title = QLabel(VIEWPORT_EXPORT_DIALOG_TITLE, dlg)
            title.setObjectName(VIEWPORT_EXPORT_DIALOG_TITLE_OBJECT_NAME)
            subtitle = QLabel(VIEWPORT_EXPORT_DIALOG_SUBTITLE, dlg)
            subtitle.setObjectName(VIEWPORT_EXPORT_DIALOG_SUBTITLE_OBJECT_NAME)
            v.addWidget(title)
            v.addWidget(subtitle)
            option_card = QFrame(dlg)
            option_card.setObjectName(VIEWPORT_EXPORT_DIALOG_CHOICE_CARD_OBJECT_NAME)
            option_layout = QVBoxLayout(option_card)
            option_layout.setContentsMargins(4, 2, 4, 4)
            option_layout.setSpacing(6)
            option_button_group = QButtonGroup(dlg)
            option_buttons: list[QRadioButton] = []
            for index, format_name in enumerate(export_formats):
                button = QRadioButton(format_name, option_card)
                option_button_group.addButton(button, index)
                button.setChecked(index == 0)
                option_buttons.append(button)
                option_layout.addWidget(button)
            v.addWidget(option_card)
            background_checkbox = QCheckBox(VIEWPORT_EXPORT_REMOVE_BACKGROUND_LABEL, dlg)
            background_checkbox.setObjectName(VIEWPORT_EXPORT_DIALOG_BACKGROUND_CHECKBOX_OBJECT_NAME)
            background_checkbox.setToolTip(VIEWPORT_EXPORT_REMOVE_BACKGROUND_TOOLTIP)
            v.addWidget(background_checkbox)
            for button in option_buttons:
                button.toggled.connect(
                    lambda checked, current=button: background_checkbox.setEnabled(
                        checked and current.text() == VIEWPORT_EXPORT_FORMAT_PNG
                    )
                )
            button_box = QDialogButtonBox(dlg)
            export_button = button_box.addButton(
                VIEWPORT_EXPORT_DIALOG_EXPORT_BUTTON,
                QDialogButtonBox.ButtonRole.AcceptRole,
            )
            cancel_button = button_box.addButton(
                VIEWPORT_EXPORT_DIALOG_CANCEL_BUTTON,
                QDialogButtonBox.ButtonRole.RejectRole,
            )
            export_button.setObjectName(VIEWPORT_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME)
            cancel_button.setObjectName(VIEWPORT_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME)
            export_button.clicked.connect(dlg.accept)
            cancel_button.clicked.connect(dlg.reject)
            button_box.setCenterButtons(True)
            v.addWidget(button_box)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return

            selected_format = next(
                (
                    button.text()
                    for button in option_buttons
                    if button.isChecked()
                ),
                VIEWPORT_EXPORT_FORMAT_PNG,
            )
            fmt = selected_format
            remove_background = (
                background_checkbox.isChecked()
                and selected_format == VIEWPORT_EXPORT_FORMAT_PNG
            )
            filepath = get_save_file_name(
                self,
                VIEWPORT_EXPORT_DIALOG_TITLE,
                f"viewport.{fmt.lower()}",
                export_formats[fmt],
                launcher=self.export_btn,
            )
            if not filepath:
                return
            try:
                self.export_viewport(fmt, filepath, remove_background)
                if fmt == VIEWPORT_EXPORT_FORMAT_SVG:
                    self._viewport_export_finished(filepath)
            except Exception as exc:
                self.status.setText(f"Export failed: {exc}")

        def show_render_settings(self) -> None:
            """Open settings that render directly in the main viewport."""
            if self.current_model is None:
                self._set_render_settings_button_active(False)
                self.status.setText(self.tr("gen_first"))
                return
            self._show_main_render_settings()

        def _show_main_render_settings(self) -> None:
            from .main_render_settings_window import MainRenderSettingsWindow

            window = getattr(self, "main_render_settings_window", None)
            if window is None:
                window = MainRenderSettingsWindow(
                    self,
                    self.render_preset_repository,
                )
                self.main_render_settings_window = window
            else:
                window.refresh_target()
            window.setWindowIcon(self.render_button.icon())
            window.show()
            window.raise_()
            window.activateWindow()
            self._set_render_settings_button_active(True)

        def _set_render_settings_button_active(self, active: bool) -> None:
            button = getattr(self, "render_button", None)
            if button is None:
                return
            button.blockSignals(True)
            button.setChecked(active)
            button.blockSignals(False)

        def _refresh_main_render_settings_target(self) -> None:
            window = getattr(self, "main_render_settings_window", None)
            if window is not None:
                window.refresh_target()

        def _close_main_render_settings(self) -> None:
            window = getattr(self, "main_render_settings_window", None)
            if window is not None:
                window.close()
                window.deleteLater()
            self._set_render_settings_button_active(False)
            self.main_render_settings_window = None
            self.render_settings_axes_actor = None
