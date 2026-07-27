import importlib

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QWidget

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
                return super().eventFilter(obj, event)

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
