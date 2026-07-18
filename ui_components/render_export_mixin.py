

import numpy as np
from services.model_service_constants import FUSION_RESULT_MODES
from services.window_size_state import bind_window_size_state

from services.file_dialog_history import get_save_file_name

from localization import UI_LABELS
from .button_styles import material_color_button_style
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
    DEFAULT_SECTION_CAP_COLOR,
    DEFAULT_SECTION_SOLID_VIEW_ENABLED,
)
from ui_components.render_style_constants import SURFACE_MESH_EDGE_COLOR, SURFACE_MESH_EDGE_OPACITY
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

class RenderExportMixin:
        def _update_key_light(self, _=None) -> None:
            if self.key_light is None:
                return
            az = np.radians(_slider_to_azimuth(self.light_az_slider.value()))
            el = np.radians(_slider_to_elevation(self.light_el_slider.value()))
            self.key_light.position = preview_light_positions(float(az), float(el))[0]
            self.plotter.render()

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
            self.section_cap_enabled = DEFAULT_SECTION_SOLID_VIEW_ENABLED
            self.section_cap_color = DEFAULT_SECTION_CAP_COLOR
            self.surface_mesh_edge_color = SURFACE_MESH_EDGE_COLOR
            self.surface_mesh_edge_opacity = SURFACE_MESH_EDGE_OPACITY

        def _sync_default_appearance_controls(self) -> None:
            self._set_widget_value("tone_slider", DEFAULT_CURRENT_TONE)
            self._set_widget_value("lighting_slider", DEFAULT_CURRENT_LIGHTING)
            self._set_widget_value("roughness_slider", DEFAULT_MATERIAL_ROUGHNESS)
            self._set_widget_value("metallic_slider", DEFAULT_MATERIAL_METALLIC)
            self._set_widget_value("light_az_slider", _azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES))
            self._set_widget_value("light_el_slider", _elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES))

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

        def _render_default_appearance(self) -> None:
            if getattr(self, "current_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)

        def _current_material_render_color(self) -> str:
            return _compute_display_color(self.current_color, self.current_tone)

        def _sync_material_color_controls(self, render_color: str | None = None) -> None:
            color = render_color or self._current_material_render_color()
            self._sync_dialog_color_button(color)
            self._sync_material_color_button(color)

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
            button.setStyleSheet(material_color_button_style(render_color))

        def on_tone_changed(self, value: int) -> None:
            self.current_tone = value
            self._fast_update_color(update_surface_material=False)

        def on_lighting_changed(self, value: int) -> None:
            self.current_lighting = value
            if self.current_mesh is None:
                return
            if not self._apply_lighting_to_current_scene():
                self.apply_render_settings(reset_camera=False)

        def _apply_lighting_to_current_scene(self) -> bool:
            actor_updated = self._apply_lighting_to_current_actors()
            lights_updated = self._apply_lighting_to_current_lights()
            if not actor_updated and not lights_updated:
                return False
            self.plotter.render()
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
                    pass
            prop = self.current_mesh_actor.GetProperty()
            try:
                prop.SetInterpolationToPBR()
            except Exception:
                pass
            prop.SetColor(*rgb)
            prop.SetRoughness(roughness)
            prop.SetMetallic(metallic)
            refresh_section = getattr(self, "_refresh_section_cap_for_material_color", None)
            if callable(refresh_section):
                refresh_section(render=False)
            self.plotter.render()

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
            self.plotter.render()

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
                pass
            prop.SetRoughness(roughness)
            prop.SetMetallic(metallic)

        def _region_colored_render_active(self) -> bool:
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
            )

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
            )
            if not filepath:
                return
            try:
                self.export_viewport(fmt, filepath, remove_background)
                self.status.setText(f"Exported: {filepath}")
                if hasattr(self, "_show_export_notification"):
                    self._show_export_notification(filepath)
            except Exception as exc:
                self.status.setText(f"Export failed: {exc}")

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
                self.status.setText(self.tr("gen_first"))
                return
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
            if opened_count == 0:
                detail = errors[0] if errors else "Visualization windows could not be created."
                self.status.setText(detail)
                return
            if errors:
                self.status.setText(f"Opened {opened_count} visualization windows. Some failed: {errors[0]}")
                return
            self.status.setText(self.tr("compare_opened"))
