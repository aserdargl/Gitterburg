import json
import importlib
from pathlib import Path

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog,
    QFontComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
from services.file_dialog_history import get_save_file_name
from services.window_size_state import bind_window_size_state
from constants import WINDOW_GEOMETRY_KEY_UI_EDIT_INSPECTOR_DIALOG

try:
    from shiboken6 import isValid as _is_valid_qt_object
except Exception:  # pragma: no cover
    _is_valid_qt_object = None

try:
    from PySide6 import sip as _qt_sip
except Exception:  # pragma: no cover
    try:
        _qt_sip = importlib.import_module("sip")
    except Exception:  # pragma: no cover
        _qt_sip = None

_isdeleted = getattr(_qt_sip, "isdeleted", None)


def _is_qt_object_deleted(obj: object) -> bool:
    if obj is None:
        return True
    if _isdeleted is not None:
        try:
            return bool(_isdeleted(obj))
        except Exception:
            return False
    if _is_valid_qt_object is not None:
        try:
            return not bool(_is_valid_qt_object(obj))
        except Exception:
            return False
    return False

class UiEditInspectorMixin:
        def _open_ui_edit_inspector(self, widget: QWidget) -> None:
            if widget is None:
                return
            self._select_ui_edit_widget(widget)
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Edit: {self._widget_edit_id(widget)}")
            dialog.resize(540, 500)
            bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_UI_EDIT_INSPECTOR_DIALOG)
            dialog.setMinimumWidth(540)
            dialog.setStyleSheet(
                "QDialog { background: #F7F8FA; }"
                "QLabel { color: #1F2933; font-size: 10pt; }"
                "QLineEdit, QSpinBox { background: white; border: 1px solid #C8D0D8; "
                "border-radius: 3px; padding: 2px 5px; min-height: 22px; }"
                "QComboBox { background: white; border: 1px solid #C8D0D8; "
                "border-radius: 3px; padding: 2px 0px 2px 5px; min-height: 22px; }"
                "QPushButton { background: #FFFFFF; color: #1F2933; border: 1px solid #C8D0D8; "
                "border-radius: 3px; padding: 0px; font-weight: 600; }"
                "QPushButton:hover { background: #EEF2F6; }"
                "QPushButton#Primary { background: #2563EB; color: white; border: 1px solid #1D4ED8; }"
            )

            root = QVBoxLayout(dialog)
            root.setContentsMargins(10, 10, 10, 10)
            root.setSpacing(8)

            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(6)
            root.addLayout(grid)

            geom = widget.geometry()
            x_spin = self._make_ui_edit_spin(0, 5000, geom.x())
            y_spin = self._make_ui_edit_spin(0, 5000, geom.y())
            width_spin = self._make_ui_edit_spin(1, 3000, max(1, geom.width()))
            height_spin = self._make_ui_edit_spin(1, 3000, max(1, geom.height()))

            font = widget.font()
            font_combo = QFontComboBox()
            font_combo.setCurrentFont(font)
            font_size_spin = self._make_ui_edit_spin(1, 72, max(1, font.pointSize() if font.pointSize() > 0 else 10))
            bold_check = QCheckBox("Bold")
            italic_check = QCheckBox("Italic")
            underline_check = QCheckBox("Underline")
            bold_check.setChecked(font.bold())
            italic_check.setChecked(font.italic())
            underline_check.setChecked(font.underline())

            text_edit = QLineEdit(self._widget_edit_text(widget))
            text_edit.setEnabled(self._widget_accepts_edit_text(widget))

            align_combo = QComboBox()
            align_combo.addItems(["Keep", "Left", "Center", "Right"])
            padding_x_spin = self._make_ui_edit_spin(0, 80, 0)
            padding_y_spin = self._make_ui_edit_spin(0, 80, 0)
            radius_spin = self._make_ui_edit_spin(0, 80, 0)

            colors = {
                "background": None,
                "text": None,
                "border": None,
            }

            row = 0
            for label_text, control in [
                ("X Position", x_spin),
                ("Y Position", y_spin),
                ("Width", width_spin),
                ("Height", height_spin),
                ("Text", text_edit),
                ("Font", font_combo),
                ("Font Size", font_size_spin),
            ]:
                grid.addWidget(QLabel(label_text), row, 0)
                grid.addWidget(control, row, 1, 1, 3)
                row += 1

            style_row = QHBoxLayout()
            style_row.addWidget(bold_check)
            style_row.addWidget(italic_check)
            style_row.addWidget(underline_check)
            style_row.addStretch(1)
            grid.addWidget(QLabel("Style"), row, 0)
            grid.addLayout(style_row, row, 1, 1, 3)
            row += 1

            grid.addWidget(QLabel("Text Alignment"), row, 0)
            grid.addWidget(align_combo, row, 1, 1, 3)
            row += 1

            grid.addWidget(QLabel("Horizontal / Vertical Padding"), row, 0)
            grid.addWidget(padding_x_spin, row, 1)
            grid.addWidget(padding_y_spin, row, 2)
            row += 1

            grid.addWidget(QLabel("Corner Radius"), row, 0)
            grid.addWidget(radius_spin, row, 1, 1, 3)
            row += 1

            color_row = QHBoxLayout()
            for role, title in [("background", "Background"), ("text", "Text"), ("border", "Border")]:
                button = QPushButton(title)
                button.clicked.connect(lambda _checked=False, r=role, b=button: self._choose_inspector_color(colors, r, b))
                color_row.addWidget(button)
            grid.addWidget(QLabel("Colors"), row, 0)
            grid.addLayout(color_row, row, 1, 1, 3)
            row += 1

            button_row = QHBoxLayout()
            apply_button = QPushButton("Apply")
            apply_button.setObjectName("Primary")
            close_button = QPushButton("Close")
            button_row.addStretch(1)
            button_row.addWidget(apply_button)
            button_row.addWidget(close_button)
            root.addLayout(button_row)

            apply_button.clicked.connect(
                lambda: self._apply_inspector_values(
                    widget,
                    {
                        "x": x_spin,
                        "y": y_spin,
                        "width": width_spin,
                        "height": height_spin,
                        "text": text_edit,
                        "font_combo": font_combo,
                        "font_size": font_size_spin,
                        "bold": bold_check,
                        "italic": italic_check,
                        "underline": underline_check,
                        "align": align_combo,
                        "padding_x": padding_x_spin,
                        "padding_y": padding_y_spin,
                        "radius": radius_spin,
                        "colors": colors,
                    },
                )
            )
            close_button.clicked.connect(dialog.close)
            self._ui_edit_inspector_dialog = dialog
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()

        def _make_ui_edit_spin(self, minimum: int, maximum: int, value: int) -> QSpinBox:
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setValue(int(value))
            return spin

        def _choose_inspector_color(self, colors: dict, role: str, button: QPushButton) -> None:
            chosen = QColorDialog.getColor(QColor("#FFFFFF"), self, f"Choose {role} color")
            if not chosen.isValid():
                return
            colors[role] = chosen.name()
            button.setStyleSheet(f"background: {chosen.name()}; color: #111827;")

        def _apply_inspector_values(self, widget: QWidget, controls: dict) -> None:
            if widget is None:
                return
            widget_id = self._widget_edit_id(widget)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(widget))

            x = int(controls["x"].value())
            y = int(controls["y"].value())
            width = max(1, int(controls["width"].value()))
            height = max(1, int(controls["height"].value()))
            if widget.pos().x() != x or widget.pos().y() != y:
                self._float_widget_for_edit(widget)
            widget.setMinimumSize(width, height)
            widget.setMaximumSize(width, height)
            widget.setGeometry(x, y, width, height)

            if self._widget_accepts_edit_text(widget):
                text = controls["text"].text()
                widget.setText(text)

            font = QFont(controls["font_combo"].currentFont())
            font.setPointSize(int(controls["font_size"].value()))
            font.setBold(bool(controls["bold"].isChecked()))
            font.setItalic(bool(controls["italic"].isChecked()))
            font.setUnderline(bool(controls["underline"].isChecked()))
            widget.setFont(font)

            align = controls["align"].currentText()
            self._apply_widget_alignment_property(widget, align)

            overrides = {
                "padding_x": int(controls["padding_x"].value()),
                "padding_y": int(controls["padding_y"].value()),
                "alignment": align,
                "radius": int(controls["radius"].value()),
            }
            colors = {key: value for key, value in controls["colors"].items() if value}
            style_parts = [
                self._style_from_ui_layout_overrides(widget, overrides),
                self._style_from_ui_color_overrides(widget, colors),
            ]
            base_style = self._ui_edit_selected_styles.get(widget_id, widget.styleSheet() or "")
            combined_style = " ".join([base_style, *(part for part in style_parts if part)]).strip()

            style_change = self.ui_edit_style_changes.setdefault(widget_id, {})
            style_change.update(
                {
                    "style_sheet": combined_style,
                    "layout": overrides,
                    "font": {
                        "family": font.family(),
                        "size": int(font.pointSize()),
                        "bold": bool(font.bold()),
                        "italic": bool(font.italic()),
                        "underline": bool(font.underline()),
                    },
                }
            )
            if self._widget_accepts_edit_text(widget):
                style_change["text"] = controls["text"].text()
            if colors:
                style_change["color_overrides"] = colors

            self._apply_ui_edit_selection_style(widget, combined_style)
            self._record_ui_edit_change(widget)
            self._sync_ui_edit_controls(widget)
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText(f"Edited: {widget_id}")

        def _set_ui_edit_snap_enabled(self, enabled: bool) -> None:
            self.ui_edit_snap_enabled = bool(enabled)
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText("Snap grid is ON" if enabled else "Snap grid is OFF")

        def _set_ui_edit_snap_size(self, value: int) -> None:
            self.ui_edit_snap_size = max(1, int(value))

        def _set_ui_edit_guides_enabled(self, enabled: bool) -> None:
            self.ui_edit_guides_enabled = bool(enabled)
            if not enabled:
                self._hide_ui_edit_guides()
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText("Smart guides are ON" if enabled else "Smart guides are OFF")

        def _set_ui_edit_guide_tolerance(self, value: int) -> None:
            self.ui_edit_guide_tolerance = max(1, int(value))

        def _apply_ui_edit_color(self, color_role: str) -> None:
            widget = getattr(self, "ui_edit_selected_widget", None)
            if widget is None:
                if hasattr(self, "ui_edit_status_label"):
                    self.ui_edit_status_label.setText("Select a UI element before changing colors.")
                return
            chosen = QColorDialog.getColor(QColor("#FFFFFF"), self, f"Choose {color_role} color")
            if not chosen.isValid():
                return
            color = chosen.name()
            for target in self._ui_edit_targets():
                widget_id = self._widget_edit_id(target)
                self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
                style_change = self.ui_edit_style_changes.setdefault(widget_id, {})
                overrides = style_change.setdefault("color_overrides", {})
                overrides[color_role] = color

                base_style = style_change.get("style_sheet") or self._ui_edit_selected_styles.get(widget_id, target.styleSheet())
                override_style = self._style_from_ui_color_overrides(target, overrides)
                combined_style = f"{base_style} {override_style}".strip()
                style_change["style_sheet"] = combined_style
                self._ui_edit_last_selected_style = combined_style
                self._apply_ui_edit_selection_style(target, combined_style)
                self._record_ui_edit_change(target)
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText(f"{color_role.title()} color changed: {color}")

        def _style_from_ui_color_overrides(self, widget: QWidget, overrides: dict) -> str:
            parts = []
            if "background" in overrides:
                parts.append(f"background-color: {overrides['background']};")
            if "text" in overrides:
                parts.append(f"color: {overrides['text']};")
            if "border" in overrides:
                parts.append(f"border: 1.5px solid {overrides['border']};")
            if not parts:
                return ""
            selector = self._ui_edit_qss_selector(widget)
            return f"{selector} {{ " + " ".join(parts) + " }"

        def _ui_edit_qss_selector(self, widget: QWidget) -> str:
            for cls in widget.__class__.mro():
                name = cls.__name__
                if name.startswith("Q") and name not in {"QWidget", "QObject"}:
                    return name
            return "*"

        def export_ui_edit_changes(self) -> None:
            if not getattr(self, "ui_edit_changes", None):
                if hasattr(self, "ui_edit_status_label"):
                    self.ui_edit_status_label.setText("No UI changes to export.")
                return
            default_path = str(Path.home() / "ald_ui_changes.json")
            filepath = get_save_file_name(
                self,
                "Export UI Changes",
                default_path,
                "JSON Files (*.json)",
            )
            if not filepath:
                return
            payload = {
                "version": 1,
                "note": "Only changed UI values are included. Export this after finishing all edits.",
                "changes": self.ui_edit_changes,
            }
            Path(filepath).write_text(json.dumps(payload, indent=2), encoding="utf-8")
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText(f"Exported: {filepath}")

        def eventFilter(self, obj, event):
            if not isinstance(obj, QWidget) or _is_qt_object_deleted(obj) or self._is_ui_edit_control(obj):
                return super().eventFilter(obj, event)

            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
                page_builder = getattr(self, "page_builder", None)
                override = getattr(page_builder, "_handle_ui_edit_context_menu_override", None)
                override = getattr(self, "_handle_ui_edit_context_menu_override", override)
                global_pos = event.globalPosition().toPoint()
                if callable(override) and override(obj, global_pos):
                    return True
                additive = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self._show_ui_edit_context_menu(obj, global_pos, additive=additive)
                return True

            if not getattr(self, "ui_edit_mode_enabled", False):
                return super().eventFilter(obj, event)

            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                additive = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self._select_ui_edit_widget(obj, additive=additive)
                self._clear_ui_edit_hover()
                self._ui_edit_drag_offset = event.position().toPoint()
                resize_edge = self._resize_edge_for_pos(obj, self._ui_edit_drag_offset)
                self._ui_edit_drag_widget = obj
                self._ui_edit_resize_edge = resize_edge
                if not resize_edge:
                    for target in self._ui_edit_targets():
                        if target.parentWidget() is not self:
                            self._float_widget_for_edit(target)
                self._ui_edit_resize_start_geom = obj.geometry()
                self._ui_edit_resize_start_global = event.globalPosition().toPoint()
                self._ui_edit_group_drag_start = {
                    target: QRect(target.geometry()) for target in self._ui_edit_targets()
                }
                return True

            if event.type() == QEvent.Type.MouseMove and self._ui_edit_drag_widget is None:
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    self._apply_ui_edit_hover_style(obj)
                elif self._ui_edit_hover_widget is not None:
                    self._clear_ui_edit_hover()
                return super().eventFilter(obj, event)

            if event.type() in {QEvent.Type.Leave, QEvent.Type.KeyRelease} and self._ui_edit_hover_widget is not None:
                self._clear_ui_edit_hover()
                return super().eventFilter(obj, event)

            if event.type() == QEvent.Type.MouseMove and self._ui_edit_drag_widget is obj:
                if self._ui_edit_resize_edge:
                    self._apply_resize_from_drag(obj, event.globalPosition().toPoint())
                    return True
                self._apply_move_from_drag(obj, event.globalPosition().toPoint())
                return True

            if event.type() == QEvent.Type.MouseButtonRelease and self._ui_edit_drag_widget is obj:
                for target in self._ui_edit_targets():
                    self._record_ui_edit_change(target)
                self._ui_edit_drag_widget = None
                self._ui_edit_group_drag_start = {}
                self._ui_edit_resize_edge = ""
                self._hide_ui_edit_guides()
                return True

            return super().eventFilter(obj, event)
