

import numpy as np
from PySide6.QtCore import QTimer
from services.window_size_state import bind_window_size_state

from services.file_dialog_history import get_save_file_name

from .custom_widgets import (
    _compute_display_color,
    _slider_to_azimuth,
    _slider_to_elevation,
    _azimuth_to_slider,
    _elevation_to_slider,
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
)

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

class RenderExportMixin:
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

        def on_matte_toggled(self, checked: bool) -> None:
            self.matte_enabled = bool(checked)
            self._refresh_matte_controls()
            if self.current_mesh is not None:
                self.apply_render_settings(reset_camera=False)

        def on_matte_strength_changed(self, value: int) -> None:
            self.matte_strength = int(value)
            self._refresh_matte_controls()
            if self.current_mesh is not None:
                self._schedule_matte_rerender()

        def _schedule_matte_rerender(self) -> None:
            timer = getattr(self, "_matte_rerender_timer", None)
            if timer is None:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(self._apply_matte_rerender)
                self._matte_rerender_timer = timer
            timer.stop()
            timer.start(45)

        def _apply_matte_rerender(self) -> None:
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
            render_color = self._apply_matte_to_hex(_compute_display_color(self.current_color, self.current_tone))
            if self.current_vedo_mesh is not None:
                try:
                    self.current_vedo_mesh.c(render_color)
                    self.plotter.render()
                except Exception:
                    pass
                return
            if self.current_mesh_actor is not None:
                try:
                    import pyvista as pv

                    rgb = pv.Color(render_color).float_rgb
                    prop = self.current_mesh_actor.GetProperty()
                    prop.SetColor(*rgb)
                    self.plotter.render()
                except Exception:
                    pass
                return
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
