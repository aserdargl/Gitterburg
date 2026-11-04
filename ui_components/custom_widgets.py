import colorsys
from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QAbstractSpinBox, QComboBox, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QWidget

from constants import (
    DISPLAY_TONE_CURVE_EXPONENT,
    DISPLAY_TONE_LIGHTNESS_MAX,
    DISPLAY_TONE_LIGHTNESS_MIN,
    DISPLAY_TONE_SLIDER_ABS_MAX,
    EQUATION_TEXT_MIN_HEIGHT,
    EQUATION_TEXT_RESIZE_GRIP_SIZE,
    EQUATION_TEXT_USER_MAX_HEIGHT,
    MODEL_COLOR,
)
from ui_components.dropdown_styles import standard_dropdown_popup_style
from ui_components.main_window_startup_constants import INPUT_TEXT_FONT_SIZE_PROPERTY
from ui_components.main_window_state_constants import DEFAULT_INPUT_TEXT_FONT_SIZE
from ui_components.compact_button_tooltips import set_short_option_purpose


class _EditableLabel(QLineEdit):
    """
    A QLineEdit that renders as a bold label in read-only mode.
    Double-click to enter edit mode; Enter or focus-out to commit.
    Escape discards the unsaved input and restores the previous value.
    API-compatible with QLineEdit (.text(), .setText(), textChanged signal).
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._saved_text = text
        self._is_editing = False
        self.setReadOnly(True)
        self.setFrame(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setDragEnabled(False)
        self._apply_label_style()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Double-click to rename")
        self.editingFinished.connect(self._finish_editing)

    def _font_px(self) -> int:
        app = QApplication.instance()
        if app is None:
            return DEFAULT_INPUT_TEXT_FONT_SIZE
        return max(
            DEFAULT_INPUT_TEXT_FONT_SIZE,
            int(app.property(INPUT_TEXT_FONT_SIZE_PROPERTY) or DEFAULT_INPUT_TEXT_FONT_SIZE),
        )

    def _apply_label_style(self):
        self.setFrame(False)
        self.setStyleSheet(
            "QLineEdit { font-weight: 700; color: #352E18; border: 0px; "
            f"font-size: {self._font_px()}px; background: transparent; "
            "background-color: transparent; padding: 1px 0; selection-background-color: transparent; "
            "selection-color: #352E18; }"
            "QLineEdit:focus { border: 0px; background: transparent; background-color: transparent; }"
        )

    def _apply_edit_style(self):
        self.setFrame(True)
        self.setStyleSheet(
            "QLineEdit { font-weight: 700; color: #352E18; "
            f"font-size: {self._font_px()}px; border: 1px solid #C0AE7A; border-radius: 3px; "
            "background: white !important; padding: 1px 4px; }"
        )

    # ------------------------------------------------------------------ #
    def mousePressEvent(self, event):
        if not self._is_editing:
            event.ignore()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if not self._is_editing:
            self._saved_text = self.text()
            self._is_editing = True
            self.setReadOnly(False)
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)
            self.setCursor(Qt.CursorShape.IBeamCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._apply_edit_style()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.selectAll()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def focusOutEvent(self, event):
        self._finish_editing()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clearFocus()          # triggers focusOutEvent → _commit
            self._finish_editing()
            event.accept()
        elif event.key() == Qt.Key.Key_Escape:
            self._is_editing = False
            self.setText(self._saved_text)
            self.setReadOnly(True)
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._apply_label_style()
            self.clearFocus()
        else:
            super().keyPressEvent(event)

    def _finish_editing(self):
        if self._is_editing:
            self._commit()

    def _commit(self):
        text = self.text().strip()
        if not text:
            self.setText(self._saved_text)
        self._saved_text = self.text()
        self._is_editing = False
        self.setReadOnly(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._apply_label_style()


class _EditablePercentLabel(QLineEdit):
    valueSubmitted = Signal(int)

    def __init__(self, value: int = 0, parent=None):
        super().__init__(parent)
        self._saved_value = int(value)
        self._is_editing = False
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setReadOnly(True)
        self.setToolTip("Double-click to edit")
        self.set_percent_value(self._saved_value)
        self._apply_label_style()

    def _apply_label_style(self) -> None:
        self.setStyleSheet(
            "QLineEdit { color: #111827; border: none; background: transparent; "
            "font-size: 9px; font-weight: 600; padding: 0px; }"
        )

    def _apply_edit_style(self) -> None:
        self.setStyleSheet(
            "QLineEdit { color: #111827; background: #FFFFFF; border: 1px solid #CBD5E1; "
            "border-radius: 4px; font-size: 9px; font-weight: 600; padding: 0px 4px; }"
        )

    def set_percent_value(self, value: int) -> None:
        if self._is_editing:
            return
        self._saved_value = int(max(-100, min(100, value)))
        text = "0%" if self._saved_value == 0 else f"{self._saved_value:+d}%"
        self.setText(text)

    def mouseDoubleClickEvent(self, event):
        if not self._is_editing:
            self._is_editing = True
            self.setReadOnly(False)
            self.setText(str(self._saved_value))
            self._apply_edit_style()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.selectAll()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def focusOutEvent(self, event):
        if self._is_editing:
            self._commit()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clearFocus()
        elif event.key() == Qt.Key.Key_Escape:
            self._is_editing = False
            self.setReadOnly(True)
            self._apply_label_style()
            self.set_percent_value(self._saved_value)
        else:
            super().keyPressEvent(event)

    def _commit(self) -> None:
        try:
            value = int(float((self.text() or "0").replace("%", "").strip()))
        except ValueError:
            value = self._saved_value
        value = int(max(-100, min(100, value)))
        self._is_editing = False
        self.setReadOnly(True)
        self._apply_label_style()
        self._saved_value = value
        self.set_percent_value(value)
        self.valueSubmitted.emit(value)

def _MeshRotationStyle():
    """Left-drag rotates the mesh actor in world space; axes stay fixed."""
    import vtk

    class _LazyMeshRotationStyle(vtk.vtkInteractorStyleTrackballCamera):
        def __init__(self):
            super().__init__()
            self._actor = None
            self._drag = False
            self._last = (0, 0)
            self.AddObserver("LeftButtonPressEvent", self._on_press)
            self.AddObserver("LeftButtonReleaseEvent", self._on_release)
            self.AddObserver("MouseMoveEvent", self._on_move)

        def set_actor(self, actor):
            self._actor = actor
            if actor is not None:
                actor.SetUserMatrix(vtk.vtkMatrix4x4())

        def _on_press(self, obj, event):
            self._last = self.GetInteractor().GetEventPosition()
            self._drag = True

        def _on_release(self, obj, event):
            self._drag = False

        def _on_move(self, obj, event):
            if not self._drag or self._actor is None:
                return
            iren = self.GetInteractor()
            x, y = iren.GetEventPosition()
            dx, dy = x - self._last[0], y - self._last[1]
            self._last = (x, y)

            cam = iren.GetRenderWindow().GetRenderers().GetFirstRenderer().GetActiveCamera()
            vup = list(cam.GetViewUp())
            dop = list(cam.GetDirectionOfProjection())
            right = [0.0, 0.0, 0.0]
            vtk.vtkMath.Cross(dop, vup, right)
            vtk.vtkMath.Normalize(right)
            vtk.vtkMath.Normalize(vup)

            t = vtk.vtkTransform()
            t.PostMultiply()
            t.Concatenate(self._actor.GetMatrix())
            t.RotateWXYZ(dx * 0.4, vup[0], vup[1], vup[2])
            t.RotateWXYZ(-dy * 0.4, right[0], right[1], right[2])
            self._actor.SetUserTransform(t)
            from services.render_scheduler import request_render
            request_render(iren.GetRenderWindow())

    return _LazyMeshRotationStyle()


class _ChoiceButtonGroup(QWidget):
    currentTextChanged = Signal(str)

    def _active_style(self) -> str:
        font_px = int(QApplication.instance().property("input_button_font_size") or 8)
        return (
            "QPushButton { background: #2B3A55; color: white; border-radius: 4px; "
            f"border: 1px solid #1E2E4A; font-size: {font_px}px; font-weight: 700; padding: 0px; }}"
        )

    def _inactive_style(self) -> str:
        font_px = int(QApplication.instance().property("input_button_font_size") or 8)
        return (
            "QPushButton { background: #EAE6D4; color: #352E18; border-radius: 4px; "
            f"border: 1px solid #C8C09A; font-size: {font_px}px; font-weight: 600; padding: 0px; }}"
            "QPushButton:hover { background: #D8D2B8; }"
        )

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self._options = list(options)
        self._current = self._options[0] if self._options else ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self._buttons = {}
        for opt in self._options:
            btn = QPushButton(opt)
            if len(str(opt).strip()) <= 2:
                set_short_option_purpose(btn, str(opt))
            btn.setCheckable(True)
            btn.setFixedHeight(24)
            btn.clicked.connect(lambda _checked=False, o=opt: self._select(o))
            self._buttons[opt] = btn
            layout.addWidget(btn)
        self._apply_styles()

    def _select(self, option):
        if option in self._buttons:
            self._current = option
            self._apply_styles()
            self.currentTextChanged.emit(option)

    def _apply_styles(self):
        for opt, btn in self._buttons.items():
            btn.blockSignals(True)
            btn.setChecked(opt == self._current)
            btn.setStyleSheet(self._active_style() if opt == self._current else self._inactive_style())
            btn.blockSignals(False)

    def currentText(self):
        return self._current

    def setCurrentText(self, text):
        if text in self._buttons:
            self._select(text)


class _DragScrollArea(QScrollArea):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._dragging = False
        self._drag_anchor = QPoint()
        self._drag_source = None
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.viewport().installEventFilter(self)

    def _install_drag_filter(self, widget):
        widget.installEventFilter(self)
        for child in widget.findChildren(QWidget):
            child.installEventFilter(self)

    def setWidget(self, widget):
        super().setWidget(widget)
        if widget is not None:
            self._install_drag_filter(widget)

    def _begin_drag(self, source, global_pos):
        self._dragging = True
        self._drag_source = source
        self._drag_anchor = global_pos
        self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)

    def _move_drag(self, global_pos):
        delta = global_pos - self._drag_anchor
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
        self._drag_anchor = global_pos

    def _end_drag(self):
        self._dragging = False
        self._drag_source = None
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def eventFilter(self, obj, event):
        # Auto-install filter on new child widgets added after setWidget()
        if event.type() == QEvent.Type.ChildAdded:
            child = event.child()
            if isinstance(child, QWidget):
                self._install_drag_filter(child)
            return False
        is_drag_press = (
            event.type() == QEvent.Type.MouseButtonPress and (
                event.button() == Qt.MouseButton.MiddleButton or
                (event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.AltModifier))
            )
        )
        is_drag_release = (
            event.type() == QEvent.Type.MouseButtonRelease and self._dragging and (
                event.button() == Qt.MouseButton.MiddleButton or
                (event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.AltModifier))
            )
        )
        if is_drag_press:
            self._begin_drag(obj, event.globalPosition().toPoint())
            event.accept()
            return True
        if event.type() == QEvent.Type.MouseMove and self._dragging:
            self._move_drag(event.globalPosition().toPoint())
            event.accept()
            return True
        if is_drag_release:
            self._end_drag()
            event.accept()
            return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.AltModifier)
        ):
            self._begin_drag(self.viewport(), event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._move_drag(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and (
            event.button() == Qt.MouseButton.MiddleButton or
            (event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.AltModifier))
        ):
            self._end_drag()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if not QApplication.mouseButtons():
            self._end_drag()
        super().leaveEvent(event)


class _NoScrollComboBox(QComboBox):
    """Shared non-scrolling dropdown with the application's light popup family."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_standard_popup_style()

    def showPopup(self):
        self._apply_standard_popup_style()
        _fit_combo_popup_width(self)
        super().showPopup()

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()

    def _apply_standard_popup_style(self) -> None:
        popup_style = standard_dropdown_popup_style()
        if popup_style not in self.styleSheet():
            self.setStyleSheet(self.styleSheet() + popup_style)


def _fit_combo_popup_width(combo: QComboBox) -> None:
    view = combo.view()
    if view is None:
        return
    metrics = combo.fontMetrics()
    max_text_width = combo.width()
    for index in range(combo.count()):
        max_text_width = max(max_text_width, metrics.horizontalAdvance(combo.itemText(index)))
    popup_width = min(max(combo.width(), max_text_width + 48), 720)
    view.setMinimumWidth(popup_width)
    view.setTextElideMode(Qt.TextElideMode.ElideNone)


class _NoScrollSlider(QSlider):
    def wheelEvent(self, event):
        event.ignore()


class _DragScrollPlainTextEdit(QPlainTextEdit):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._dragging = False
        self._drag_anchor = QPoint()
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._dragging = True
            self._drag_anchor = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            current_pos = event.position().toPoint()
            delta = current_pos - self._drag_anchor
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self._drag_anchor = current_pos
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.MiddleButton:
            self._dragging = False
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if not QApplication.mouseButtons():
            self._dragging = False
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        super().leaveEvent(event)


class _EquationResizeGrip(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.setFixedSize(EQUATION_TEXT_RESIZE_GRIP_SIZE, EQUATION_TEXT_RESIZE_GRIP_SIZE)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#FCFBF5"))
        self._draw_grip_lines(painter)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.editor._begin_resize_from_global(event.globalPosition().toPoint(), event)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.editor._resizing:
            self.editor._resize_to_global(event.globalPosition().toPoint(), event)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.editor._is_resize_release(event):
            self.editor._finish_resize(event)
            return
        super().mouseReleaseEvent(event)

    def _draw_grip_lines(self, painter: QPainter) -> None:
        pen = QPen(QColor("#8A7A4F"))
        pen.setWidth(1)
        painter.setPen(pen)
        edge = self.width() - 1
        for offset in (3, 7, 11):
            painter.drawLine(edge - offset, edge, edge, edge - offset)


class _ResizableDragScrollPlainTextEdit(_DragScrollPlainTextEdit):
    userHeightChanged = Signal(int)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._resizing = False
        self._resize_anchor_y = 0
        self._resize_start_height = 0
        self._user_sized = False
        self._resize_grip = _EquationResizeGrip(self)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

    def has_user_height(self) -> bool:
        """Return whether the user manually sized this equation box."""
        return self._user_sized

    def set_user_height(self, height: int) -> None:
        """Apply a persisted or dragged equation box height."""
        self._user_sized = True
        self.setFixedHeight(self._clamped_height(height))
        self._refresh_parent_geometry()

    def mousePressEvent(self, event):
        if self._is_resize_press(event):
            self._begin_resize(event)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resizing:
            self._resize_to(event)
            return
        self._sync_resize_cursor(event)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._is_resize_release(event):
            self._finish_resize(event)
            return
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_resize_grip()

    def _is_resize_press(self, event) -> bool:
        return event.button() == Qt.MouseButton.LeftButton and self._in_resize_zone(event)

    def _is_resize_release(self, event) -> bool:
        return self._resizing and event.button() == Qt.MouseButton.LeftButton

    def _in_resize_zone(self, event) -> bool:
        point = event.position().toPoint()
        return (
            point.x() >= self.viewport().width() - EQUATION_TEXT_RESIZE_GRIP_SIZE
            and point.y() >= self.viewport().height() - EQUATION_TEXT_RESIZE_GRIP_SIZE
        )

    def _begin_resize(self, event) -> None:
        self._begin_resize_from_global(event.globalPosition().toPoint(), event)

    def _begin_resize_from_global(self, global_pos: QPoint, event) -> None:
        self._resizing = True
        self._resize_anchor_y = int(global_pos.y())
        self._resize_start_height = int(self.height())
        self.viewport().setCursor(Qt.CursorShape.SizeVerCursor)
        event.accept()

    def _resize_to(self, event) -> None:
        self._resize_to_global(event.globalPosition().toPoint(), event)

    def _resize_to_global(self, global_pos: QPoint, event) -> None:
        delta = int(global_pos.y()) - self._resize_anchor_y
        self.set_user_height(self._resize_start_height + delta)
        event.accept()

    def _finish_resize(self, event) -> None:
        self._resizing = False
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self.userHeightChanged.emit(int(self.height()))
        event.accept()

    def _sync_resize_cursor(self, event) -> None:
        cursor = Qt.CursorShape.SizeVerCursor if self._in_resize_zone(event) else Qt.CursorShape.IBeamCursor
        self.viewport().setCursor(cursor)

    @staticmethod
    def _clamped_height(height: int) -> int:
        return max(EQUATION_TEXT_MIN_HEIGHT, min(EQUATION_TEXT_USER_MAX_HEIGHT, int(height)))

    def _refresh_parent_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            parent.updateGeometry()
        self.updateGeometry()
        self._position_resize_grip()

    def _position_resize_grip(self) -> None:
        size = EQUATION_TEXT_RESIZE_GRIP_SIZE
        self._resize_grip.move(max(0, self.width() - size), max(0, self.height() - size))
        self._resize_grip.raise_()


class _ComboScrollFilter(QObject):
    """Application-level filter: keep wheel scrolling from changing form values."""
    def eventFilter(self, obj, event):
        if isinstance(obj, QComboBox) and event.type() in {
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
            QEvent.Type.FocusIn,
        }:
            _fit_combo_popup_width(obj)
        if isinstance(obj, QComboBox) and event.type() == QEvent.Type.Wheel:
            if not obj.view().isVisible():
                event.ignore()
                return True
        if isinstance(obj, QAbstractSpinBox) and event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return False


def _compute_display_color(base_hex, tone_value):
    base = _normalized_display_base_color(base_hex)
    r, g, b = (int(base[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    hue, lightness, saturation = colorsys.rgb_to_hls(r, g, b)
    lightness = _tone_adjusted_lightness(lightness, tone_value)
    r2, g2, b2 = colorsys.hls_to_rgb(hue, _clamp_unit(lightness), saturation)
    return "#{:02X}{:02X}{:02X}".format(
        int(round(_clamp_unit(r2) * 255)),
        int(round(_clamp_unit(g2) * 255)),
        int(round(_clamp_unit(b2) * 255)),
    )


def _normalized_display_base_color(base_hex) -> str:
    raw = str(base_hex or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in raw):
        return raw.upper()
    return MODEL_COLOR.lstrip("#").upper()


def _tone_adjusted_lightness(lightness: float, tone_value: int) -> float:
    tone = _normalized_tone_value(tone_value)
    if tone == 0:
        return lightness
    amount = (abs(tone) / DISPLAY_TONE_SLIDER_ABS_MAX) ** DISPLAY_TONE_CURVE_EXPONENT
    target = _tone_lightness_target(lightness, tone)
    return lightness + ((target - lightness) * amount)


def _normalized_tone_value(tone_value) -> int:
    try:
        tone = int(tone_value)
    except (TypeError, ValueError):
        tone = 0
    return max(-DISPLAY_TONE_SLIDER_ABS_MAX, min(DISPLAY_TONE_SLIDER_ABS_MAX, tone))


def _tone_lightness_target(lightness: float, tone: int) -> float:
    if tone < 0:
        return min(lightness, DISPLAY_TONE_LIGHTNESS_MIN)
    return max(lightness, DISPLAY_TONE_LIGHTNESS_MAX)


def _clamp_unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _slider_to_azimuth(slider_value):
    return slider_value * 3.6


def _slider_to_elevation(slider_value):
    return slider_value * 0.89


def _azimuth_to_slider(angle):
    return int(round(angle / 3.6))


def _elevation_to_slider(angle):
    return int(round(angle / 0.89))
