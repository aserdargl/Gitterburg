
import importlib

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QLineEdit, QMenu,
    QPushButton, QWidget,
)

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


from .ui_edit_inspector_mixin import UiEditInspectorMixin

class UiEditMixin(UiEditInspectorMixin):
    def _init_ui_edit_mode(self) -> None:
        self.ui_edit_mode_enabled = False
        self.ui_edit_selected_widget = None
        self.ui_edit_selected_widgets = []
        self.ui_edit_originals = {}
        self.ui_edit_changes = {}
        self.ui_edit_style_changes = {}
        self.ui_edit_floating_originals = {}
        self.ui_edit_snap_enabled = True
        self.ui_edit_snap_size = 8
        self.ui_edit_guides_enabled = True
        self.ui_edit_guide_tolerance = 4
        self._ui_edit_drag_widget = None
        self._ui_edit_drag_offset = QPoint()
        self._ui_edit_group_drag_start = {}
        self._ui_edit_resize_edge = ""
        self._ui_edit_resize_start_geom = None
        self._ui_edit_resize_start_global = QPoint()
        self._ui_edit_hguide = None
        self._ui_edit_vguide = None
        self._ui_edit_last_selected_style = ""
        self._ui_edit_selected_styles = {}
        self._ui_edit_hover_widget = None
        self._ui_edit_hover_style = ""
        self._ui_edit_inspector_dialog = None
        self._ui_edit_event_filter_installed = False
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            self._ui_edit_event_filter_installed = True

    def _set_ui_edit_mode(self, enabled: bool) -> None:
        self.ui_edit_mode_enabled = bool(enabled)
        app = QApplication.instance()
        if app is not None and not getattr(self, "_ui_edit_event_filter_installed", False):
            app.installEventFilter(self)
            self._ui_edit_event_filter_installed = True
        if hasattr(self, "ui_edit_status_label"):
            self.ui_edit_status_label.setText("Edit mode is ON" if enabled else "Edit mode is OFF")
        if not enabled:
            self._clear_ui_edit_selection()

    def _clear_ui_edit_selection(self) -> None:
        for widget in list(getattr(self, "ui_edit_selected_widgets", [])):
            try:
                widget_id = self._widget_edit_id(widget)
                widget.setStyleSheet(self._ui_edit_selected_styles.get(widget_id, ""))
            except Exception:
                pass
        self.ui_edit_selected_widget = None
        self.ui_edit_selected_widgets = []
        self._ui_edit_drag_widget = None
        self._ui_edit_group_drag_start = {}
        self._ui_edit_resize_edge = ""
        self._hide_ui_edit_guides()
        self._ui_edit_last_selected_style = ""
        self._ui_edit_selected_styles = {}
        self._clear_ui_edit_hover()
        if hasattr(self, "ui_edit_selected_label"):
            self.ui_edit_selected_label.setText("Selected: none")

    def _widget_edit_id(self, widget: QWidget) -> str:
        for key, candidate in getattr(self, "inputs", {}).items():
            if candidate is widget:
                return f"input.{key}"
        for name, candidate in self.__dict__.items():
            if candidate is widget and not name.startswith("_") and not name.startswith("ui_edit_"):
                return f"attr.{name}"
        text = ""
        if hasattr(widget, "text"):
            try:
                text = str(widget.text()).strip()
            except Exception:
                text = ""
        suffix = f":{text}" if text else f":{id(widget)}"
        return f"{widget.__class__.__name__}{suffix}"

    def _ui_edit_button_presets(self) -> dict[str, str]:
        return {
            "Keep Current": "",
            "Sharp Dense": "QPushButton { background: #F7F8FA; color: #15202B; font-weight: 700; border-radius: 0px; border: 1px solid #7D8790; padding: 0px; } QPushButton:hover { background: #E8EDF2; } QPushButton:pressed { background: #D9E1EA; padding: 0px; }",
            "Square Command": "QPushButton { background: #26313D; color: #F5F7FA; font-weight: 800; border-radius: 2px; border: 1px solid #111820; padding: 0px; text-align: center; } QPushButton:hover { background: #344252; } QPushButton:pressed { background: #1C252F; padding: 0px; }",
            "Toolbar Tight": "QPushButton { background: #EEF1F4; color: #1C2733; font-weight: 700; border-radius: 3px; border: 1px solid #B2BBC5; padding: 0px; font-size: 10px; } QPushButton:hover { background: #DCE4EC; } QPushButton:pressed { background: #CAD5DF; padding: 0px; }",
            "Flat Underline": "QPushButton { background: transparent; color: #244E78; font-weight: 800; border-radius: 0px; border: none; border-bottom: 2px solid #4A7CAD; padding: 0px; } QPushButton:hover { background: rgba(74,124,173,0.10); }",
            "Sidebar Block": "QPushButton { background: #FFFFFF; color: #26313D; font-weight: 800; border-radius: 0px; border: none; border-left: 4px solid #4F8F3A; padding: 0px; text-align: center; } QPushButton:hover { background: #EEF6EC; }",
            "Inset Panel": "QPushButton { background: #E8E2D1; color: #2C2418; font-weight: 700; border-radius: 4px; border-top: 1px solid #9B8E70; border-left: 1px solid #9B8E70; border-right: 1px solid #FFF8E8; border-bottom: 1px solid #FFF8E8; padding: 0px; } QPushButton:pressed { border-top: 1px solid #FFF8E8; border-left: 1px solid #FFF8E8; border-right: 1px solid #9B8E70; border-bottom: 1px solid #9B8E70; padding: 0px; }",
            "Pill Action": "QPushButton { background: #5E9B50; color: white; font-weight: 800; border-radius: 15px; border: 1px solid #3D7034; padding: 0px; } QPushButton:hover { background: #70AD62; } QPushButton:pressed { background: #4D8242; padding: 0px; }",
            "Outline Thin": "QPushButton { background: #FFFFFF; color: #27577E; font-weight: 700; border-radius: 1px; border: 1px solid #477CA8; padding: 0px; } QPushButton:hover { background: #E8F1FA; }",
            "Danger Compact": "QPushButton { background: #A34A42; color: white; font-weight: 800; border-radius: 2px; border: 1px solid #6E2D28; padding: 0px; } QPushButton:hover { background: #B95A51; }",
            "Minimal Text": "QPushButton { background: transparent; color: #1F2933; font-weight: 700; border-radius: 0px; border: none; padding: 0px; } QPushButton:hover { color: #1F5F99; text-decoration: underline; }",
        }

    def _ensure_ui_edit_guides(self) -> None:
        if self._ui_edit_hguide is None:
            self._ui_edit_hguide = QFrame(self)
            self._ui_edit_hguide.setStyleSheet("background: #1E88E5;")
            self._ui_edit_hguide.setFixedHeight(1)
            self._ui_edit_hguide.hide()
        if self._ui_edit_vguide is None:
            self._ui_edit_vguide = QFrame(self)
            self._ui_edit_vguide.setStyleSheet("background: #1E88E5;")
            self._ui_edit_vguide.setFixedWidth(1)
            self._ui_edit_vguide.hide()

    def _hide_ui_edit_guides(self) -> None:
        for guide in (self._ui_edit_hguide, self._ui_edit_vguide):
            if guide is not None:
                guide.hide()

    def _resize_edge_for_pos(self, widget: QWidget, pos: QPoint) -> str:
        margin = 7
        edge = ""
        if pos.x() <= margin:
            edge += "l"
        elif pos.x() >= widget.width() - margin:
            edge += "r"
        if pos.y() <= margin:
            edge += "t"
        elif pos.y() >= widget.height() - margin:
            edge += "b"
        return edge

    def _apply_resize_from_drag(self, widget: QWidget, global_pos: QPoint) -> None:
        if self._ui_edit_resize_start_geom is None:
            return
        geom = self._ui_edit_resize_start_geom
        delta = global_pos - self._ui_edit_resize_start_global
        x, y, w, h = geom.x(), geom.y(), geom.width(), geom.height()
        min_w, min_h = 12, 12
        if "l" in self._ui_edit_resize_edge:
            x += delta.x()
            w -= delta.x()
        if "r" in self._ui_edit_resize_edge:
            w += delta.x()
        if "t" in self._ui_edit_resize_edge:
            y += delta.y()
            h -= delta.y()
        if "b" in self._ui_edit_resize_edge:
            h += delta.y()
        w = max(min_w, w)
        h = max(min_h, h)
        if self.ui_edit_snap_enabled:
            x = self._snap_value(x)
            y = self._snap_value(y)
            w = max(min_w, self._snap_value(w))
            h = max(min_h, self._snap_value(h))
        widget.setMinimumSize(w, h)
        widget.setMaximumSize(w, h)
        widget.setGeometry(x, y, w, h)
        self._sync_ui_edit_controls(widget)
        self._record_ui_edit_change(widget)

    def _apply_move_from_drag(self, widget: QWidget, global_pos: QPoint) -> None:
        start_geom = self._ui_edit_group_drag_start.get(widget)
        if start_geom is None:
            return
        delta = global_pos - self._ui_edit_resize_start_global
        target_pos = QPoint(start_geom.x() + delta.x(), start_geom.y() + delta.y())
        if self.ui_edit_snap_enabled:
            target_pos.setX(self._snap_value(target_pos.x()))
            target_pos.setY(self._snap_value(target_pos.y()))
        target_pos = self._apply_smart_guides(widget, target_pos)
        move_delta = target_pos - start_geom.topLeft()
        for target in self._ui_edit_targets():
            original_geom = self._ui_edit_group_drag_start.get(target)
            if original_geom is None:
                continue
            if target.parentWidget() is not self:
                self._float_widget_for_edit(target)
            new_pos = original_geom.topLeft() + move_delta
            target.move(new_pos)
            self._record_ui_edit_change(target)
        self._sync_ui_edit_controls(widget)

    def _apply_smart_guides(self, widget: QWidget, target: QPoint) -> QPoint:
        if not self.ui_edit_guides_enabled:
            self._hide_ui_edit_guides()
            return target
        parent = widget.parentWidget()
        if parent is None:
            return target
        self._ensure_ui_edit_guides()
        tolerance = max(1, int(self.ui_edit_guide_tolerance))
        w, h = widget.width(), widget.height()
        target_edges_x = {
            "left": target.x(),
            "center": target.x() + w // 2,
            "right": target.x() + w,
        }
        target_edges_y = {
            "top": target.y(),
            "center": target.y() + h // 2,
            "bottom": target.y() + h,
        }
        best_x = None
        best_y = None
        for other in parent.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if other is widget or other in getattr(self, "ui_edit_selected_widgets", []) or not other.isVisible() or self._is_ui_edit_control(other):
                continue
            g = other.geometry()
            refs_x = [g.x(), g.x() + g.width() // 2, g.x() + g.width()]
            refs_y = [g.y(), g.y() + g.height() // 2, g.y() + g.height()]
            for target_name, target_value in target_edges_x.items():
                for ref in refs_x:
                    dist = abs(target_value - ref)
                    if dist <= tolerance and (best_x is None or dist < best_x[0]):
                        best_x = (dist, target_name, ref)
            for target_name, target_value in target_edges_y.items():
                for ref in refs_y:
                    dist = abs(target_value - ref)
                    if dist <= tolerance and (best_y is None or dist < best_y[0]):
                        best_y = (dist, target_name, ref)

        snapped = QPoint(target)
        if best_x is not None:
            _, target_name, ref = best_x
            if target_name == "left":
                snapped.setX(ref)
            elif target_name == "center":
                snapped.setX(ref - w // 2)
            else:
                snapped.setX(ref - w)
            main_x = parent.mapTo(self, QPoint(ref, 0)).x()
            self._ui_edit_vguide.setGeometry(main_x, 0, 1, self.height())
            self._ui_edit_vguide.show()
            self._ui_edit_vguide.raise_()
        elif self._ui_edit_vguide is not None:
            self._ui_edit_vguide.hide()
        if best_y is not None:
            _, target_name, ref = best_y
            if target_name == "top":
                snapped.setY(ref)
            elif target_name == "center":
                snapped.setY(ref - h // 2)
            else:
                snapped.setY(ref - h)
            main_y = parent.mapTo(self, QPoint(0, ref)).y()
            self._ui_edit_hguide.setGeometry(0, main_y, self.width(), 1)
            self._ui_edit_hguide.show()
            self._ui_edit_hguide.raise_()
        elif self._ui_edit_hguide is not None:
            self._ui_edit_hguide.hide()
        return snapped

    def _ui_edit_dropdown_presets(self) -> dict[str, str]:
        return {
            "Keep Current": "",
            "Sharp Tight Arrow Box": "QComboBox { background: #FFFFFF; color: #1F2933; border: 1px solid #7D8790; border-radius: 0px; padding: 1px 0px 1px 4px; } QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 18px; border-left: 1px solid #9AA4AE; background: #E7EBEF; } QComboBox:hover { background: #F4F7FA; }",
            "Dark Split Arrow": "QComboBox { background: #2F3640; color: #F4F0E8; border: 1px solid #151A20; border-radius: 2px; padding: 2px 0px 2px 6px; font-weight: 700; } QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 22px; border-left: 1px solid #111820; background: #1E2630; }",
            "Beige Compact": "QComboBox { background: #F7F0D8; color: #352A16; border: 1px solid #C8B87A; border-radius: 2px; padding: 2px 0px 2px 5px; } QComboBox::drop-down { width: 18px; border-left: 1px solid #C8B87A; background: #E9DCA9; }",
            "Blue Outline Dense": "QComboBox { background: #FFFFFF; color: #27577E; border: 1px solid #477CA8; border-radius: 1px; padding: 2px 0px 2px 5px; font-weight: 700; } QComboBox::drop-down { width: 20px; border-left: 1px solid #477CA8; background: #E8F1FA; }",
            "Green Filled Split": "QComboBox { background: #5E9B50; color: white; border: 1px solid #3D7034; border-radius: 3px; padding: 3px 0px 3px 7px; font-weight: 800; } QComboBox::drop-down { width: 22px; border-left: 1px solid #3D7034; background: #477D3D; }",
            "Underline Select": "QComboBox { background: transparent; color: #22384F; border: none; border-bottom: 2px solid #67839E; border-radius: 0px; padding: 1px 0px 1px 3px; } QComboBox::drop-down { width: 18px; border: none; }",
            "Pill Select": "QComboBox { background: #FFFFFF; color: #334155; border: 1px solid #CBD5E1; border-radius: 14px; padding: 3px 0px 3px 10px; } QComboBox::drop-down { width: 22px; border: none; background: transparent; }",
            "Square Utility": "QComboBox { background: #FAFAFA; color: #1B2633; border: 1px solid #9FAAB7; border-radius: 0px; padding: 2px 0px 2px 5px; } QComboBox::drop-down { width: 18px; border-left: 1px solid #C8D0D8; background: #EEF1F4; }",
        }

    def _snapshot_widget_geometry(self, widget: QWidget) -> dict:
        geom = widget.geometry()
        return {
            "x": int(geom.x()),
            "y": int(geom.y()),
            "width": int(geom.width()),
            "height": int(geom.height()),
            "minimum_width": int(widget.minimumWidth()),
            "minimum_height": int(widget.minimumHeight()),
            "maximum_width": int(widget.maximumWidth()),
            "maximum_height": int(widget.maximumHeight()),
        }

    def _ui_edit_targets(self) -> list[QWidget]:
        targets = [w for w in getattr(self, "ui_edit_selected_widgets", []) if w is not None]
        if targets:
            return targets
        widget = getattr(self, "ui_edit_selected_widget", None)
        return [widget] if widget is not None else []

    def _float_widget_for_edit(self, widget: QWidget) -> None:
        if widget is None or widget.parentWidget() is self:
            return
        widget_id = self._widget_edit_id(widget)
        self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(widget))
        self.ui_edit_floating_originals.setdefault(
            widget_id,
            {
                "parent": widget.parentWidget(),
                "geometry": widget.geometry(),
            },
        )
        pos = widget.mapTo(self, QPoint(0, 0))
        size = widget.size()
        widget.setParent(self)
        widget.setGeometry(pos.x(), pos.y(), size.width(), size.height())
        widget.show()
        widget.raise_()
        self.ui_edit_style_changes.setdefault(widget_id, {})["floating"] = True
        self._record_ui_edit_change(widget)

    def _apply_ui_edit_selection_style(self, widget: QWidget, base_style: str | None = None) -> None:
        widget_id = self._widget_edit_id(widget)
        if base_style is None:
            base_style = self._ui_edit_selected_styles.get(widget_id, widget.styleSheet() or "")
        self._ui_edit_selected_styles[widget_id] = base_style
        widget.setStyleSheet(
            base_style
            + " outline: 2px dashed #D67A00; background-color: rgba(255, 244, 214, 0.25);"
        )

    def _apply_ui_edit_hover_style(self, widget: QWidget) -> None:
        if widget is None or widget in getattr(self, "ui_edit_selected_widgets", []):
            return
        if self._ui_edit_hover_widget is widget:
            return
        self._clear_ui_edit_hover()
        self._ui_edit_hover_widget = widget
        self._ui_edit_hover_style = widget.styleSheet() or ""
        widget.setStyleSheet(
            self._ui_edit_hover_style
            + " outline: 1px solid rgba(88, 102, 74, 0.75); background-color: rgba(228, 224, 210, 0.22);"
        )

    def _clear_ui_edit_hover(self) -> None:
        widget = getattr(self, "_ui_edit_hover_widget", None)
        if widget is not None and widget not in getattr(self, "ui_edit_selected_widgets", []):
            try:
                widget.setStyleSheet(self._ui_edit_hover_style)
            except Exception:
                pass
        self._ui_edit_hover_widget = None
        self._ui_edit_hover_style = ""

    def _select_ui_edit_widget(self, widget: QWidget, additive: bool = False) -> None:
        if widget is None or widget is self or self._is_ui_edit_control(widget):
            return
        if widget in getattr(self, "ui_edit_selected_widgets", []):
            self.ui_edit_selected_widget = widget
            if hasattr(self, "ui_edit_selected_label"):
                count = len(self.ui_edit_selected_widgets)
                label = f"Selected: {count} widgets" if count > 1 else f"Selected: {self._widget_edit_id(widget)}"
                self.ui_edit_selected_label.setText(label)
            self._sync_ui_edit_controls(widget)
            self._sync_ui_edit_font_controls(widget)
            self._sync_ui_edit_layout_controls(widget)
            self._sync_ui_edit_text_control(widget)
            return
        if not additive:
            self._clear_ui_edit_selection()
        self.ui_edit_selected_widget = widget
        widget_id = self._widget_edit_id(widget)
        self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(widget))
        base_style = widget.styleSheet() or ""
        self.ui_edit_selected_widgets.append(widget)
        self._ui_edit_last_selected_style = base_style
        self._apply_ui_edit_selection_style(widget, base_style)
        if hasattr(self, "ui_edit_selected_label"):
            count = len(self.ui_edit_selected_widgets)
            label = f"Selected: {count} widgets" if count > 1 else f"Selected: {widget_id}"
            self.ui_edit_selected_label.setText(label)
        self._sync_ui_edit_controls(widget)
        if hasattr(self, "ui_edit_style_combo"):
            self.ui_edit_style_combo.blockSignals(True)
            self.ui_edit_style_combo.setCurrentText("Keep Current")
            self.ui_edit_style_combo.blockSignals(False)
        if hasattr(self, "ui_edit_dropdown_style_combo"):
            self.ui_edit_dropdown_style_combo.blockSignals(True)
            self.ui_edit_dropdown_style_combo.setCurrentText("Keep Current")
            self.ui_edit_dropdown_style_combo.blockSignals(False)
        self._sync_ui_edit_font_controls(widget)
        self._sync_ui_edit_layout_controls(widget)
        self._sync_ui_edit_text_control(widget)

    def _is_ui_edit_control(self, widget: QWidget) -> bool:
        if _is_qt_object_deleted(widget):
            return True
        if widget.window() is not self:
            return True
        dialog = getattr(self, "theme_dialog", None)
        if dialog is not None and (widget is dialog or dialog.isAncestorOf(widget)):
            return True
        return False

    def _sync_ui_edit_controls(self, widget: QWidget) -> None:
        controls = getattr(self, "ui_edit_geometry_controls", None)
        if not controls:
            return
        geom = widget.geometry()
        values = {
            "x": geom.x(),
            "y": geom.y(),
            "width": geom.width(),
            "height": geom.height(),
        }
        for key, spin in controls.items():
            spin.blockSignals(True)
            spin.setValue(int(values[key]))
            spin.blockSignals(False)

    def _apply_ui_edit_geometry(self) -> None:
        widget = getattr(self, "ui_edit_selected_widget", None)
        controls = getattr(self, "ui_edit_geometry_controls", None)
        if widget is None or not controls:
            return
        x = controls["x"].value()
        y = controls["y"].value()
        if self.ui_edit_snap_enabled:
            x = self._snap_value(x)
            y = self._snap_value(y)
        width = max(1, controls["width"].value())
        height = max(1, controls["height"].value())
        for target in self._ui_edit_targets():
            current_pos = target.pos()
            if target is widget and (current_pos.x() != x or current_pos.y() != y):
                self._float_widget_for_edit(target)
            target.setMinimumSize(width, height)
            target.setMaximumSize(width, height)
            target.resize(width, height)
            if target is widget:
                target.move(x, y)
            self._record_ui_edit_change(target)

    def _snap_value(self, value: int) -> int:
        size = max(1, int(getattr(self, "ui_edit_snap_size", 8)))
        return int(round(int(value) / size) * size)

    def _record_ui_edit_change(self, widget: QWidget) -> None:
        widget_id = self._widget_edit_id(widget)
        original = self.ui_edit_originals.get(widget_id, {})
        current = self._snapshot_widget_geometry(widget)
        changed = {key: value for key, value in current.items() if original.get(key) != value}
        if changed:
            self.ui_edit_changes[widget_id] = changed
        elif widget_id in self.ui_edit_changes:
            del self.ui_edit_changes[widget_id]
        if widget_id in self.ui_edit_style_changes:
            self.ui_edit_changes.setdefault(widget_id, {}).update(self.ui_edit_style_changes[widget_id])
        if hasattr(self, "ui_edit_changes_label"):
            self.ui_edit_changes_label.setText(f"Changed widgets: {len(self.ui_edit_changes)}")

    def _sync_ui_edit_layout_controls(self, widget: QWidget) -> None:
        if not hasattr(self, "ui_edit_padding_x_spin"):
            return
        self.ui_edit_padding_x_spin.blockSignals(True)
        self.ui_edit_padding_y_spin.blockSignals(True)
        self.ui_edit_padding_x_spin.setValue(0)
        self.ui_edit_padding_y_spin.setValue(0)
        self.ui_edit_padding_x_spin.blockSignals(False)
        self.ui_edit_padding_y_spin.blockSignals(False)
        self.ui_edit_alignment_combo.blockSignals(True)
        self.ui_edit_alignment_combo.setCurrentText("Keep")
        self.ui_edit_alignment_combo.blockSignals(False)

    def _apply_ui_edit_layout_style(self) -> None:
        widget = getattr(self, "ui_edit_selected_widget", None)
        if widget is None or not hasattr(self, "ui_edit_padding_x_spin"):
            return
        align = self.ui_edit_alignment_combo.currentText()
        padding_x = int(self.ui_edit_padding_x_spin.value())
        padding_y = int(self.ui_edit_padding_y_spin.value())
        for target in self._ui_edit_targets():
            widget_id = self._widget_edit_id(target)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
            style_change = self.ui_edit_style_changes.setdefault(widget_id, {})
            layout_overrides = {
                "padding_x": padding_x,
                "padding_y": padding_y,
                "alignment": align,
                "radius": int(getattr(self, "ui_edit_radius_spin", None).value()) if hasattr(self, "ui_edit_radius_spin") else None,
            }
            style_change["layout"] = layout_overrides
            base_style = style_change.get("style_sheet") or self._ui_edit_selected_styles.get(widget_id, target.styleSheet())
            layout_style = self._style_from_ui_layout_overrides(target, layout_overrides)
            combined_style = f"{base_style} {layout_style}".strip()
            style_change["style_sheet"] = combined_style
            self._ui_edit_last_selected_style = combined_style
            self._apply_widget_alignment_property(target, align)
            self._apply_ui_edit_selection_style(target, combined_style)
            self._record_ui_edit_change(target)

    def _style_from_ui_layout_overrides(self, widget: QWidget, overrides: dict) -> str:
        selector = self._ui_edit_qss_selector(widget)
        parts = [
            f"padding-left: {overrides['padding_x']}px;",
            "padding-right: 0px;" if isinstance(widget, QComboBox) else f"padding-right: {overrides['padding_x']}px;",
            f"padding-top: {overrides['padding_y']}px;",
            f"padding-bottom: {overrides['padding_y']}px;",
        ]
        if overrides.get("radius") is not None:
            parts.append(f"border-radius: {int(overrides['radius'])}px;")
        align = overrides.get("alignment", "Keep")
        if align in {"Left", "Center", "Right"}:
            parts.append(f"text-align: {align.lower()};")
        return f"{selector} {{ " + " ".join(parts) + " }"

    def _apply_widget_alignment_property(self, widget: QWidget, align: str) -> None:
        if align not in {"Left", "Center", "Right"}:
            return
        flag = {
            "Left": Qt.AlignmentFlag.AlignLeft,
            "Center": Qt.AlignmentFlag.AlignHCenter,
            "Right": Qt.AlignmentFlag.AlignRight,
        }[align] | Qt.AlignmentFlag.AlignVCenter
        if isinstance(widget, (QLineEdit, QComboBox)):
            try:
                widget.setAlignment(flag)
            except Exception:
                pass

    def _apply_ui_edit_style_preset(self, preset_name: str) -> None:
        widget = getattr(self, "ui_edit_selected_widget", None)
        if widget is None or preset_name == "Keep Current":
            return
        targets = [target for target in self._ui_edit_targets() if isinstance(target, QPushButton)]
        if not targets:
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText("Select a button before applying a button style.")
            return
        style = self._ui_edit_button_presets().get(preset_name, "")
        if not style:
            return
        for target in targets:
            widget_id = self._widget_edit_id(target)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
            self.ui_edit_style_changes[widget_id] = {
                "button_style_preset": preset_name,
                "style_sheet": style,
            }
            self._apply_ui_edit_selection_style(target, style)
            self._record_ui_edit_change(target)
        self._ui_edit_last_selected_style = style
        if hasattr(self, "ui_edit_status_label"):
            self.ui_edit_status_label.setText(f"Button style applied: {preset_name} ({len(targets)} selected)")

    def _apply_ui_edit_dropdown_preset(self, preset_name: str) -> None:
        widget = getattr(self, "ui_edit_selected_widget", None)
        if widget is None or preset_name == "Keep Current":
            return
        targets = [target for target in self._ui_edit_targets() if isinstance(target, QComboBox)]
        if not targets:
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText("Select a dropdown before applying a dropdown style.")
            return
        style = self._ui_edit_dropdown_presets().get(preset_name, "")
        if not style:
            return
        for target in targets:
            widget_id = self._widget_edit_id(target)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
            self.ui_edit_style_changes[widget_id] = {
                "dropdown_style_preset": preset_name,
                "style_sheet": style,
            }
            self._apply_ui_edit_selection_style(target, style)
            self._record_ui_edit_change(target)
        self._ui_edit_last_selected_style = style
        if hasattr(self, "ui_edit_status_label"):
            self.ui_edit_status_label.setText(f"Dropdown style applied: {preset_name} ({len(targets)} selected)")

    def _sync_ui_edit_font_controls(self, widget: QWidget) -> None:
        if not hasattr(self, "ui_edit_font_size_spin"):
            return
        font = widget.font()
        self.ui_edit_font_size_spin.blockSignals(True)
        self.ui_edit_font_size_spin.setValue(max(1, int(font.pointSize() if font.pointSize() > 0 else 10)))
        self.ui_edit_font_size_spin.blockSignals(False)
        self.ui_edit_bold_checkbox.blockSignals(True)
        self.ui_edit_bold_checkbox.setChecked(font.bold())
        self.ui_edit_bold_checkbox.blockSignals(False)
        self.ui_edit_italic_checkbox.blockSignals(True)
        self.ui_edit_italic_checkbox.setChecked(font.italic())
        self.ui_edit_italic_checkbox.blockSignals(False)
        self.ui_edit_font_family_combo.blockSignals(True)
        self.ui_edit_font_family_combo.setCurrentFont(font)
        self.ui_edit_font_family_combo.blockSignals(False)

    def _apply_ui_edit_font(self) -> None:
        widget = getattr(self, "ui_edit_selected_widget", None)
        if widget is None or not hasattr(self, "ui_edit_font_size_spin"):
            return
        font = QFont(self.ui_edit_font_family_combo.currentFont())
        font.setPointSize(int(self.ui_edit_font_size_spin.value()))
        font.setBold(bool(self.ui_edit_bold_checkbox.isChecked()))
        font.setItalic(bool(self.ui_edit_italic_checkbox.isChecked()))
        for target in self._ui_edit_targets():
            target.setFont(font)
            widget_id = self._widget_edit_id(target)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
            style_change = self.ui_edit_style_changes.setdefault(widget_id, {})
            style_change["font"] = {
                "family": font.family(),
                "size": int(font.pointSize()),
                "bold": bool(font.bold()),
                "italic": bool(font.italic()),
            }
            self._record_ui_edit_change(target)

    def _widget_edit_text(self, widget: QWidget) -> str:
        if hasattr(widget, "text"):
            try:
                return str(widget.text())
            except Exception:
                return ""
        return ""

    def _widget_accepts_edit_text(self, widget: QWidget) -> bool:
        return hasattr(widget, "setText") and hasattr(widget, "text")

    def _sync_ui_edit_text_control(self, widget: QWidget) -> None:
        if not hasattr(self, "ui_edit_text_edit"):
            return
        self.ui_edit_text_edit.blockSignals(True)
        self.ui_edit_text_edit.setEnabled(self._widget_accepts_edit_text(widget))
        self.ui_edit_text_edit.setText(self._widget_edit_text(widget))
        self.ui_edit_text_edit.blockSignals(False)

    def _apply_ui_edit_text(self, text: str) -> None:
        targets = [target for target in self._ui_edit_targets() if self._widget_accepts_edit_text(target)]
        if not targets:
            if hasattr(self, "ui_edit_status_label"):
                self.ui_edit_status_label.setText("Selected widget does not expose editable text.")
            return
        for target in targets:
            widget_id = self._widget_edit_id(target)
            self.ui_edit_originals.setdefault(widget_id, self._snapshot_widget_geometry(target))
            target.setText(text)
            style_change = self.ui_edit_style_changes.setdefault(widget_id, {})
            style_change["text"] = text
            self._record_ui_edit_change(target)
        if hasattr(self, "ui_edit_status_label"):
            self.ui_edit_status_label.setText(f"Text changed ({len(targets)} selected)")

    def _show_ui_edit_context_menu(self, widget: QWidget, global_pos: QPoint, additive: bool = False) -> None:
        self._select_ui_edit_widget(widget, additive=additive)
        menu = QMenu(self)
        view_name = str(getattr(widget, "_view_name", ""))
        default_view_action = None
        if view_name in {"Front", "Side", "Top"} and hasattr(self, "_set_custom_camera_default"):
            default_view_action = menu.addAction(f"Default görüntü yap: {view_name}")
            menu.addSeparator()
        edit_action = menu.addAction("Quick Edit")
        advanced_edit_action = menu.addAction("Advanced Edit")
        menu.addSeparator()
        export_action = menu.addAction("Export All UI Changes")
        action = menu.exec(global_pos)
        if default_view_action is not None and action is default_view_action:
            self._set_custom_camera_default(view_name)
        elif action is edit_action:
            self._open_ui_edit_inspector(widget)
        elif action is advanced_edit_action:
            self._open_ui_edit_advanced(widget)
        elif action is export_action:
            self.export_ui_edit_changes()

    def _open_ui_edit_advanced(self, widget: QWidget) -> None:
        if widget is None:
            return
        self._set_ui_edit_mode(True)
        if hasattr(self, "ui_edit_toggle"):
            self.ui_edit_toggle.blockSignals(True)
            self.ui_edit_toggle.setChecked(True)
            self.ui_edit_toggle.blockSignals(False)
        self._select_ui_edit_widget(widget)
        if hasattr(self, "open_theme_dialog"):
            self.open_theme_dialog()
        if hasattr(self, "ui_edit_status_label"):
            self.ui_edit_status_label.setText(f"Advanced edit ready: {self._widget_edit_id(widget)}")
