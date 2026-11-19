import re

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSizePolicy,
    QToolTip,
)
from constants import C_BTN_RED, MESH_UNIT_COMBO_COMPACT_PROPERTY

from tooltip_style import apply_tooltip_palette, merge_tooltip_stylesheet
from ui_components import (
    _fit_combo_popup_width,
)
from ui_components.dropdown_styles import (
    STANDARD_DROPDOWN_WIDTH,
    TPMS_STRUCTURE_DROPDOWN_PROPERTY,
    TPMS_STRUCTURE_DROPDOWN_WIDTH,
    apply_dropdown_popup_style,
    standard_dropdown_popup_style,
)
from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT, COMMAND_CONTROL_PROPERTY
from ui_components.button_layout import (
    apply_standard_button_font,
    should_keep_button_size,
    standard_button_height,
    standard_button_min_width,
)
from ui_components.button_layout_constants import STANDARD_BUTTON_FONT_PT
from ui_components.message_dialogs import show_message_box
from ui_components.status_notification_model import StatusSeverity

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
from app_version_fallback import APP_VERSION

class MainWindowFormMixin:
        def _apply_tooltip_style(self) -> None:
            app = QApplication.instance()
            if app is None:
                return
            app.setStyleSheet(merge_tooltip_stylesheet(app.styleSheet() or ""))
            tooltip_palette = apply_tooltip_palette(app.palette())
            app.setPalette(tooltip_palette)
            QToolTip.setPalette(tooltip_palette)
            if hasattr(self, "_readable_tooltip_filter"):
                self._readable_tooltip_filter.update_style()

        def _split_error_message(self, error: object) -> tuple[str, str | None]:
            fallback = "Bilinmeyen hata." if self.current_language == "TR" else "Unknown error."
            text = str(error or "").strip()
            if not text:
                return fallback, None
            trace_marker = "Traceback (most recent call last):"
            details = None
            if trace_marker in text:
                text, traceback_text = text.split(trace_marker, 1)
                details = f"{trace_marker}{traceback_text}".strip()
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            reason = lines[0] if lines else fallback
            if reason.startswith("Stage: ") and len(lines) > 1:
                stage = reason.removeprefix("Stage: ").strip()
                reason = f"{lines[1]} | Stage: {stage}"
            if details is None and len(lines) > 1:
                details = "\n".join(lines[1:]).strip() or None
            return reason, details

        def _show_error_popup(self, window_title: str, headline: str, error: object) -> None:
            reason, details = self._split_error_message(error)
            show_message_box(
                parent=self,
                icon=QMessageBox.Icon.Critical,
                title=window_title,
                text=headline,
                informative_text=reason,
                details=details,
                source_error=error,
            )

        def _report_error(self, status_message: str, window_title: str, headline: str, error: object) -> None:
            reason, _details = self._split_error_message(error)
            self.publish_status_notification(
                status_message.format(reason=reason),
                StatusSeverity.ERROR,
            )
            self._show_error_popup(window_title, headline, error)

        def _datenburg_form_stylesheet(self) -> str:
            from ui_components.datenburg_theme import datenburg_stylesheet
            font_px = int(getattr(self, "input_text_font_size", 12))
            return datenburg_stylesheet() + (
                f"QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{ font-size: {font_px}px; }}"
                f"QComboBox QAbstractItemView {{ font-size: {font_px}px; }}"
                f'QWidget[liveInputInvalid="true"] {{ border-color: {C_BTN_RED}; }}'
            )

        def _global_dropdown_style(self, control_height: int = 25) -> str:
            return self._datenburg_form_stylesheet()

        def _global_line_edit_style(self) -> str:
            return self._datenburg_form_stylesheet()

        def _global_spinbox_style(self) -> str:
            return self._datenburg_form_stylesheet()

        def _apply_global_form_control_style(self) -> None:
            dropdown_style = self._global_dropdown_style()
            for combo in self.findChildren(QComboBox):
                apply_dropdown_popup_style(combo)
                if combo.property(MESH_UNIT_COMBO_COMPACT_PROPERTY) is True:
                    combo.setStyleSheet(combo.styleSheet() + standard_dropdown_popup_style())
                    _fit_combo_popup_width(combo)
                    continue
                is_command = combo.property(COMMAND_CONTROL_PROPERTY) is True
                combo.setStyleSheet(self._global_dropdown_style(COMMAND_BUTTON_HEIGHT) if is_command else dropdown_style)
                height = COMMAND_BUTTON_HEIGHT if is_command else 25
                width = STANDARD_DROPDOWN_WIDTH
                if is_command:
                    text_width = max((combo.fontMetrics().horizontalAdvance(combo.itemText(i))
                                      for i in range(combo.count())), default=0)
                    width = max(width, min(text_width + 26, 100))
                elif combo.property(TPMS_STRUCTURE_DROPDOWN_PROPERTY):
                    width = TPMS_STRUCTURE_DROPDOWN_WIDTH
                combo.setFixedSize(width, height)
                _fit_combo_popup_width(combo)
                combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            navigation_buttons = set()
            for button in self.findChildren(QPushButton):
                if self._is_standard_button_layout_exempt(button, navigation_buttons):
                    continue
                if not should_keep_button_size(button):
                    button.setFixedHeight(standard_button_height(button))
            line_edit_style = self._global_line_edit_style()
            for line_edit in self.findChildren(QLineEdit):
                if line_edit.parentWidget() is getattr(self, "sticky_mesh_input", None):
                    continue
                if hasattr(line_edit, "_apply_label_style") and hasattr(line_edit, "_is_editing"):
                    if not getattr(line_edit, "_is_editing", False):
                        line_edit._apply_label_style()
                    continue
                line_edit.setMinimumHeight(25)
                line_edit.setMaximumHeight(25)
                line_edit.setStyleSheet(line_edit_style)
            spinbox_style = self._global_spinbox_style()
            for spinbox in self.findChildren(QSpinBox):
                spinbox.setMinimumHeight(25)
                spinbox.setMaximumHeight(25)
                spinbox.setStyleSheet(spinbox_style)
            self._normalize_button_layout()

        def _normalize_button_layout(self) -> None:
            from ui_components.gui_slices import drain_slices

            drain_slices(MainWindowFormMixin._normalize_button_layout_steps(self))

        def _normalize_button_layout_steps(self, root=None):
            for button in (root if root is not None else self).findChildren(QPushButton):
                yield
                self._sync_3d_button_effect(button)
                if button.property("workbenchCommand"):
                    from .command_button import refresh_command_button
                    refresh_command_button(button)
                    continue
                is_navigation_button = False
                is_header_button = button.property("_gitterburg_header_button") is True
                is_sub_tabs_display_button = button.property("_gitterburg_sub_tabs_display_button") is True
                is_exempt = is_navigation_button or is_header_button or is_sub_tabs_display_button
                font_pt = max(STANDARD_BUTTON_FONT_PT, getattr(button, "_gitterburg_inspector_min_font_pt", 0))
                if not is_exempt and not should_keep_button_size(button):
                    button.setFixedHeight(standard_button_height(button))
                    apply_standard_button_font(button, font_pt)
                style = button.styleSheet() or ""
                normalized_style = self._normalize_button_stylesheet(style)
                if not is_exempt and not should_keep_button_size(button):
                    normalized_style = re.sub(
                        r"font-size\s*:\s*[^;}]+",
                        f"font-size: {font_pt}pt",
                        normalized_style,
                        flags=re.IGNORECASE,
                    )
                    if "font-size" not in normalized_style.lower():
                        normalized_style = (
                            normalized_style + f"\nQPushButton {{ font-size: {font_pt}pt; }}"
                        ).strip()
                if normalized_style != style:
                    button.setStyleSheet(normalized_style)

                # Keep the existing width buckets, which were measured before
                # the inspector restored its minimum font size.
                target_width = standard_button_min_width(
                    button, font_point_size=STANDARD_BUTTON_FONT_PT if font_pt > STANDARD_BUTTON_FONT_PT else None,
                )
                if is_exempt or should_keep_button_size(button) or target_width <= 0:
                    continue
                if button.minimumWidth() < target_width:
                    button.setMinimumWidth(target_width)
                if button.maximumWidth() < target_width:
                    button.setMaximumWidth(target_width)
                if button.width() < target_width and button.maximumWidth() == target_width:
                    button.setFixedWidth(target_width)

        def _is_standard_button_layout_exempt(self, button: QPushButton, navigation_buttons: set[QPushButton]) -> bool:
            if button.property("_gitterburg_header_button") is True:
                return True
            return button.property("_gitterburg_sub_tabs_display_button") is True

        def _normalize_button_stylesheet(self, style: str) -> str:
            normalized = re.sub(
                r"\bpadding(?:-(?:left|right|top|bottom))?\s*:\s*[^;}]+;?",
                "padding: 0px;",
                style,
                flags=re.IGNORECASE,
            )
            normalized = re.sub(
                r"text-align\s*:\s*(?:left|right)\s*;?",
                "text-align: center;",
                normalized,
                flags=re.IGNORECASE,
            )
            if "text-align" not in normalized.lower():
                normalized = (normalized + "\nQPushButton { text-align: center; padding: 0px; }").strip()
            frame = "QPushButton { border-radius: 4px; border: 1px solid #6A8FB5; font-weight: 600; } QPushButton:hover { border-color: #3978BE; } QPushButton:focus { border: 1px solid #245A92; }"
            return normalized if frame in normalized else normalized + frame

        def _sync_3d_button_effect(self, button: QPushButton) -> None:
            if button.property("_custom_ui_3d_enabled") is not None:
                return
            from ui_components.button_styles import BUTTON_FAMILY_PROPERTY, ButtonFamily

            family = button.property(BUTTON_FAMILY_PROPERTY)
            if family in {ButtonFamily.COORDINATE_OPTION.value}:
                return
            if family or button.property("workbenchCommand") or button.property("_gitterburg_header_button"):
                self._apply_3d_button_effect(button)

        def _apply_3d_button_effect(self, button: QPushButton) -> None:
            if button.property("_gitterburg_3d_button") is True:
                return
            button.setProperty("_gitterburg_3d_button", True)
            self._set_3d_button_shadow(button, pressed=button.isChecked() or button.isDown())
            button.pressed.connect(lambda b=button: self._set_3d_button_shadow(b, pressed=True))
            button.released.connect(lambda b=button: self._set_3d_button_shadow(b, pressed=b.isChecked()))
            button.toggled.connect(lambda checked, b=button: self._set_3d_button_shadow(b, pressed=checked))

        def _set_3d_button_shadow(self, button: QPushButton, pressed: bool = False) -> None:
            from ui_components.datenburg_theme import configure_button_shadow

            configure_button_shadow(button, enabled=False)
