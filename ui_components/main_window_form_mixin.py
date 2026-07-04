import re

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QGraphicsDropShadowEffect,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSizePolicy,
    QToolTip,
)
from constants import MESH_UNIT_COMBO_COMPACT_PROPERTY

from resources import image_asset_path
from ui_components import (
    _fit_combo_popup_width,
)
from ui_components.button_layout import (
    apply_standard_button_font,
    should_keep_button_size,
    standard_button_height,
    standard_button_min_width,
)
from ui_components.button_layout_constants import STANDARD_BUTTON_FONT_PT
from ui_components.message_dialogs import show_message_box

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
APP_VERSION = "1.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass

class MainWindowFormMixin:
        def _apply_tooltip_style(self) -> None:
            app = QApplication.instance()
            if app is None:
                return
            tooltip_bg = "#FFF7D6"
            tooltip_border = "#D6B85A"
            tooltip_text = "#111827"
            tooltip_rule = (
                "QToolTip {"
                f"background-color: {tooltip_bg}; "
                f"background: {tooltip_bg}; "
                f"color: {tooltip_text}; "
                f"border: 1px solid {tooltip_border}; "
                "padding: 5px 8px; "
                "border-radius: 8px; "
                "opacity: 255; "
                "}"
            )
            app_style = app.styleSheet() or ""
            if "QToolTip" in app_style:
                app_style = re.sub(r"QToolTip\s*\{[^}]*\}", tooltip_rule, app_style)
            else:
                app_style = (app_style + "\n" + tooltip_rule).strip()
            app.setStyleSheet(app_style)
            tooltip_palette = app.palette()
            for group in (
                QPalette.ColorGroup.Active,
                QPalette.ColorGroup.Inactive,
                QPalette.ColorGroup.Disabled,
            ):
                tooltip_palette.setColor(group, QPalette.ColorRole.ToolTipBase, QColor(tooltip_bg))
                tooltip_palette.setColor(group, QPalette.ColorRole.ToolTipText, QColor(tooltip_text))
                tooltip_palette.setColor(group, QPalette.ColorRole.Window, QColor(tooltip_bg))
                tooltip_palette.setColor(group, QPalette.ColorRole.WindowText, QColor(tooltip_text))
            QToolTip.setPalette(tooltip_palette)
            if hasattr(self, "_readable_tooltip_filter"):
                self._readable_tooltip_filter.update_style(tooltip_bg, tooltip_border, tooltip_text)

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
            )

        def _report_error(self, status_message: str, window_title: str, headline: str, error: object) -> None:
            reason, _details = self._split_error_message(error)
            self.status.setText(status_message.format(reason=reason))
            self._show_error_popup(window_title, headline, error)

        def _global_dropdown_style(self) -> str:
            arrow_path = image_asset_path("dropdown_chevron.xpm").as_posix()
            return (
                "QComboBox { background: #FFFFFF; color: #18212F; "
                "border: 1px solid #B8C3D1; border-radius: 4px; "
                "padding: 2px 0px 2px 6px; font-size: 10pt; "
                "min-height: 22px; max-height: 22px; }"
                "QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; "
                "width: 18px; border: none; background: transparent; }"
                f"QComboBox::down-arrow {{ image: url(\"{arrow_path}\"); border: 0px; "
                "width: 12px; height: 12px; margin-right: 4px; }}"
                "QComboBox:hover { background: #FFFFFF; border: 1px solid #909EB1; }"
                "QComboBox::drop-down:hover { background: transparent; }"
                "QComboBox:focus { border: 1px solid #7F8B9D; background: #FCFDFF; }"
                "QComboBox:disabled { background: #ECF1F7; color: #8B98A9; "
                "border: 1px solid #D5DFEA; }"
                "QComboBox:disabled::drop-down { background: transparent; }"
                "QComboBox QAbstractItemView { background: #FFFFFF; color: #18212F; "
                "border: 1px solid #D5DFEA; border-radius: 4px; selection-background-color: #DEE4D6; "
                "selection-color: #0F172A; outline: 0px; padding: 4px; }"
                "QComboBox QAbstractItemView::item { min-height: 24px; padding: 4px 10px; "
                "border-radius: 8px; font-size: 10pt; }"
                "QComboBox QAbstractItemView::item:hover { background: #EEF4FF; }"
            )

        def _global_line_edit_style(self) -> str:
            return (
                "QLineEdit { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
                "border-radius: 4px; padding: 0px; font-size: 10pt; "
                "selection-background-color: #DBEAFE; min-height: 18px; max-height: 18px; }"
                "QLineEdit:focus { background: #FCFDFF; border: 1px solid #7F8B9D; }"
                "QLineEdit:disabled { background: #ECF1F7; color: #8B98A9; border: 1px solid #D5DFEA; }"
            )

        def _global_spinbox_style(self) -> str:
            return (
                "QSpinBox { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
                "border-radius: 4px; padding: 0px 10px; font-size: 10pt; min-height: 20px; max-height: 20px; }"
                "QSpinBox:focus { background: #FCFDFF; border: 1px solid #7F8B9D; }"
                "QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }"
            )

        def _apply_global_form_control_style(self) -> None:
            dropdown_style = self._global_dropdown_style()
            for combo in self.findChildren(QComboBox):
                if combo.property(MESH_UNIT_COMBO_COMPACT_PROPERTY) is True:
                    continue
                combo.setStyleSheet(dropdown_style)
                combo.setMinimumSize(108, 28)
                combo.setMaximumSize(108, 28)
                combo.setFixedSize(108, 28)
                combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                _fit_combo_popup_width(combo)
            navigation_buttons = set()
            for frame_name in ("main_tabs_frame", "sub_tabs_frame"):
                frame = getattr(self, frame_name, None)
                if frame is not None:
                    navigation_buttons.update(frame.findChildren(QPushButton))
            for button in self.findChildren(QPushButton):
                if self._is_standard_button_layout_exempt(button, navigation_buttons):
                    continue
                if not should_keep_button_size(button):
                    button.setFixedHeight(standard_button_height(button))
            line_edit_style = self._global_line_edit_style()
            for line_edit in self.findChildren(QLineEdit):
                if hasattr(line_edit, "_apply_label_style") and hasattr(line_edit, "_is_editing"):
                    if not getattr(line_edit, "_is_editing", False):
                        line_edit._apply_label_style()
                    continue
                line_edit.setMinimumHeight(22)
                line_edit.setMaximumHeight(22)
                line_edit.setStyleSheet(line_edit_style)
            spinbox_style = self._global_spinbox_style()
            for spinbox in self.findChildren(QSpinBox):
                spinbox.setMinimumHeight(22)
                spinbox.setMaximumHeight(22)
                spinbox.setStyleSheet(spinbox_style)
            self._normalize_button_layout()

        def _normalize_button_layout(self) -> None:
            for button in self.findChildren(QPushButton):
                self._sync_3d_button_effect(button)
                is_navigation_button = self._is_navigation_tab_button(button)
                is_header_button = button.property("_gitterburg_header_button") is True
                is_sub_tabs_display_button = button.property("_gitterburg_sub_tabs_display_button") is True
                is_exempt = is_navigation_button or is_header_button or is_sub_tabs_display_button
                if not is_exempt and not should_keep_button_size(button):
                    button.setFixedHeight(standard_button_height(button))
                    apply_standard_button_font(button)
                style = button.styleSheet() or ""
                normalized_style = self._normalize_button_stylesheet(style)
                if not is_exempt and not should_keep_button_size(button):
                    normalized_style = re.sub(
                        r"font-size\s*:\s*[^;}]+",
                        f"font-size: {STANDARD_BUTTON_FONT_PT}pt",
                        normalized_style,
                        flags=re.IGNORECASE,
                    )
                    if "font-size" not in normalized_style.lower():
                        normalized_style = (
                            normalized_style + f"\nQPushButton {{ font-size: {STANDARD_BUTTON_FONT_PT}pt; }}"
                        ).strip()
                if normalized_style != style:
                    button.setStyleSheet(normalized_style)

                target_width = standard_button_min_width(button)
                if is_exempt or should_keep_button_size(button) or target_width <= 0:
                    continue
                if button.minimumWidth() < target_width:
                    button.setMinimumWidth(target_width)
                if button.maximumWidth() < target_width:
                    button.setMaximumWidth(target_width)
                if button.width() < target_width and button.maximumWidth() == target_width:
                    button.setFixedWidth(target_width)

        def _is_standard_button_layout_exempt(self, button: QPushButton, navigation_buttons: set[QPushButton]) -> bool:
            if button in navigation_buttons:
                return True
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
            return normalized

        def _sync_3d_button_effect(self, button: QPushButton) -> None:
            if bool(button.property("_custom_ui_3d_enabled")):
                return
            if self._is_navigation_tab_button(button):
                self._apply_3d_button_effect(button)
                return
            if button.graphicsEffect() is not None:
                button.setGraphicsEffect(None)
            button.setProperty("_gitterburg_3d_button", False)

        def _is_navigation_tab_button(self, button: QPushButton) -> bool:
            for collection_name in ("main_tab_buttons", "sub_tab_buttons"):
                buttons = getattr(self, collection_name, {})
                if button in buttons.values():
                    return True
            return False

        def _apply_3d_button_effect(self, button: QPushButton) -> None:
            if button.property("_gitterburg_3d_button") is True:
                return
            button.setProperty("_gitterburg_3d_button", True)
            self._set_3d_button_shadow(button, pressed=False)
            button.pressed.connect(lambda b=button: self._set_3d_button_shadow(b, pressed=True))
            button.released.connect(lambda b=button: self._set_3d_button_shadow(b, pressed=False))
            button.toggled.connect(lambda checked, b=button: self._set_3d_button_shadow(b, pressed=checked))

        def _set_3d_button_shadow(self, button: QPushButton, pressed: bool = False) -> None:
            effect = QGraphicsDropShadowEffect(button)
            effect.setBlurRadius(5 if pressed else 8)
            effect.setOffset(0, 1 if pressed else 2)
            effect.setColor(QColor(0, 0, 0, 80 if pressed else 115))
            button.setGraphicsEffect(effect)
