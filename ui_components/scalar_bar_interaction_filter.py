from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from ui_components.render_style_constants import (
    SCALAR_BAR_DEFAULT_POSITION,
    SCALAR_BAR_DEFAULT_PRECISION,
    SCALAR_BAR_PRECISION_OPTIONS,
)
from ui_components.scalar_bar_title_editor import edit_scalar_bar_title, scalar_bar_title_hit
from ui_components.scalar_bar_typography_menu import add_scalar_bar_typography_actions
from ui_components.scalar_bar_state import request_scalar_bar_state_save


class ScalarBarInteractionFilter(QObject):
    """Own mouse interactions for the active scalar ruler."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self._drag_anchor: QPoint | None = None
        self._drag_origin = SCALAR_BAR_DEFAULT_POSITION

    def eventFilter(self, widget, event) -> bool:
        """Route scalar-ruler pointer events through one interaction path."""
        handlers = {
            QEvent.Type.MouseButtonPress: self._handle_press,
            QEvent.Type.MouseButtonDblClick: self._handle_double_click,
            QEvent.Type.MouseMove: self._handle_move,
            QEvent.Type.MouseButtonRelease: self._handle_release,
        }
        handler = handlers.get(event.type())
        return handler(widget, event) if handler else super().eventFilter(widget, event)

    def _handle_press(self, widget, event) -> bool:
        if not scalar_bar_hit(widget, event.position().toPoint(), self._actor()):
            return False
        if event.button() == Qt.MouseButton.RightButton:
            show_scalar_bar_menu(self.owner, event.globalPosition().toPoint())
            return _accept(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        self._drag_anchor = event.position().toPoint()
        self._drag_origin = scalar_bar_position(self.owner)
        widget.setCursor(Qt.CursorShape.ClosedHandCursor)
        return _accept(event)

    def _handle_double_click(self, widget, event) -> bool:
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if not scalar_bar_title_hit(widget, event.position().toPoint(), self._actor()):
            return False
        edit_scalar_bar_title(self.owner)
        return _accept(event)

    def _handle_move(self, widget, event) -> bool:
        if self._drag_anchor is None:
            return False
        move_scalar_bar(self.owner, widget, self._drag_anchor, event.position().toPoint(), self._drag_origin)
        return _accept(event)

    def _handle_release(self, widget, event) -> bool:
        if self._drag_anchor is None or event.button() != Qt.MouseButton.LeftButton:
            return False
        self._drag_anchor = None
        widget.unsetCursor()
        return _accept(event)

    def _actor(self):
        return getattr(self.owner, "current_scalarbar_actor", None)


def show_scalar_bar_menu(owner, global_position: QPoint) -> None:
    """Open all shared settings for the active scalar ruler."""
    menu = QMenu(getattr(owner, "preview_vtk_widget", None))
    menu.addAction(_rename_action(owner, menu))
    menu.addMenu(_precision_menu(owner, menu))
    menu.addSeparator()
    add_scalar_bar_typography_actions(owner, menu)
    menu.exec(global_position)


def _rename_action(owner, parent: QMenu) -> QAction:
    action = QAction("Rename...", parent)
    action.triggered.connect(lambda: edit_scalar_bar_title(owner))
    return action


def set_scalar_bar_precision(owner, precision: int) -> int:
    """Set label precision on both the current and future scalar rulers."""
    available = {value for value, _label in SCALAR_BAR_PRECISION_OPTIONS}
    selected = precision if precision in available else SCALAR_BAR_DEFAULT_PRECISION
    owner.scalar_bar_precision = selected
    request_scalar_bar_state_save(owner)
    actor = getattr(owner, "current_scalarbar_actor", None)
    if actor is not None:
        actor.SetLabelFormat(scalar_bar_label_format(selected))
    _render(owner)
    return selected


def scalar_bar_label_format(precision: int) -> str:
    """Return the VTK numeric label format for a decimal precision."""
    return f"%.{int(precision)}f"


def scalar_bar_position(owner) -> tuple[float, float]:
    """Return the stored scalar-ruler position."""
    position = getattr(owner, "scalar_bar_position", SCALAR_BAR_DEFAULT_POSITION)
    if not isinstance(position, (tuple, list)) or len(position) != 2:
        return SCALAR_BAR_DEFAULT_POSITION
    return float(position[0]), float(position[1])


def scalar_bar_hit(widget, point: QPoint, actor) -> bool:
    """Return whether a widget point lands anywhere on the scalar ruler."""
    if widget is None or actor is None:
        return False
    x_value = float(point.x()) / max(widget.width(), 1)
    y_value = 1.0 - (float(point.y()) / max(widget.height(), 1))
    x_origin, y_origin = actor.GetPosition()
    within_x = x_origin <= x_value <= x_origin + actor.GetWidth()
    within_y = y_origin <= y_value <= y_origin + actor.GetHeight()
    return within_x and within_y


def move_scalar_bar(owner, widget, anchor: QPoint, point: QPoint, origin: tuple[float, float]) -> None:
    """Move and persist the scalar ruler within viewport bounds."""
    actor = getattr(owner, "current_scalarbar_actor", None)
    if actor is None:
        return
    delta_x = float(point.x() - anchor.x()) / max(widget.width(), 1)
    delta_y = -float(point.y() - anchor.y()) / max(widget.height(), 1)
    position = _clamped_position(actor, origin[0] + delta_x, origin[1] + delta_y)
    owner.scalar_bar_position = position
    request_scalar_bar_state_save(owner)
    actor.SetPosition(*position)
    _render(owner)


def _precision_menu(owner, parent: QMenu) -> QMenu:
    menu = QMenu("Precision", parent)
    current = int(getattr(owner, "scalar_bar_precision", SCALAR_BAR_DEFAULT_PRECISION))
    for value, label in SCALAR_BAR_PRECISION_OPTIONS:
        action = QAction(label, menu)
        action.setCheckable(True)
        action.setChecked(value == current)
        action.triggered.connect(lambda _checked=False, selected=value: set_scalar_bar_precision(owner, selected))
        menu.addAction(action)
    return menu


def _clamped_position(actor, x_value: float, y_value: float) -> tuple[float, float]:
    maximum_x = max(0.0, 1.0 - float(actor.GetWidth()))
    maximum_y = max(0.0, 1.0 - float(actor.GetHeight()))
    return max(0.0, min(maximum_x, x_value)), max(0.0, min(maximum_y, y_value))


def _render(owner) -> None:
    renderer = getattr(getattr(owner, "plotter", None), "renderer", None)
    window = renderer.GetRenderWindow() if renderer is not None else None
    if window is not None:
        window.Render()


def _accept(event) -> bool:
    event.accept()
    return True
