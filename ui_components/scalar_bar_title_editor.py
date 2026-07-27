from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QInputDialog

from ui_components.render_style_constants import SCALAR_BAR_DEFAULT_TITLE
from ui_components.scalar_bar_state import request_scalar_bar_state_save

TITLE_HITBOX_X_PADDING = 0.02
TITLE_HITBOX_Y_START_RATIO = 0.82
TITLE_HITBOX_Y_PADDING = 0.08


class ScalarBarTitleEditFilter(QObject):
    """Open scalar-bar title rename when the user double-clicks the title area."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def eventFilter(self, obj, event) -> bool:
        """Handle double-clicks over the scalar-bar title."""
        if not self._is_title_double_click(obj, event):
            return super().eventFilter(obj, event)
        edit_scalar_bar_title(self.owner)
        event.accept()
        return True

    def _is_title_double_click(self, widget, event) -> bool:
        if event.type() != QEvent.Type.MouseButtonDblClick:
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        return scalar_bar_title_hit(widget, event.position().toPoint(), getattr(self.owner, "current_scalarbar_actor", None))


def scalar_bar_title(owner) -> str:
    """Return the current scalar-bar title."""
    title = str(getattr(owner, "scalar_bar_title", "") or "").strip()
    return title or SCALAR_BAR_DEFAULT_TITLE


def set_scalar_bar_title(owner, title: str) -> str:
    """Set the scalar-bar title and update the active actor."""
    cleaned = str(title or "").strip() or SCALAR_BAR_DEFAULT_TITLE
    owner.scalar_bar_title = cleaned
    request_scalar_bar_state_save(owner)
    actor = getattr(owner, "current_scalarbar_actor", None)
    if actor is not None and hasattr(actor, "SetTitle"):
        actor.SetTitle(cleaned)
    _render_scalar_bar_title_change(owner)
    return cleaned


def edit_scalar_bar_title(owner) -> None:
    """Prompt for a new scalar-bar title."""
    text, accepted = QInputDialog.getText(owner, "Rename Ruler", "Title:", text=scalar_bar_title(owner))
    if accepted:
        set_scalar_bar_title(owner, text)


def scalar_bar_title_hit(widget, point, actor) -> bool:
    """Return whether a widget point lands over the scalar-bar title area."""
    if widget is None or actor is None:
        return False
    width, height = max(widget.width(), 1), max(widget.height(), 1)
    x_norm = float(point.x()) / float(width)
    y_norm = 1.0 - (float(point.y()) / float(height))
    return _title_hit_from_actor(x_norm, y_norm, actor)


def _title_hit_from_actor(x_norm: float, y_norm: float, actor) -> bool:
    x0, y0 = _actor_position(actor)
    x1, y1 = x0 + _actor_width(actor), y0 + _actor_height(actor)
    return (
        x0 - TITLE_HITBOX_X_PADDING <= x_norm <= x1 + TITLE_HITBOX_X_PADDING
        and y0 + ((y1 - y0) * TITLE_HITBOX_Y_START_RATIO) <= y_norm <= y1 + TITLE_HITBOX_Y_PADDING
    )


def _actor_position(actor) -> tuple[float, float]:
    try:
        x, y = actor.GetPosition()
        return float(x), float(y)
    except Exception:
        return 0.86, 0.17


def _actor_width(actor) -> float:
    try:
        return float(actor.GetWidth())
    except Exception:
        return 0.12


def _actor_height(actor) -> float:
    try:
        return float(actor.GetHeight())
    except Exception:
        return 0.60


def _render_scalar_bar_title_change(owner) -> None:
    renderer = getattr(getattr(owner, "plotter", None), "renderer", None)
    if renderer is not None:
        render_window = renderer.GetRenderWindow()
        if render_window is not None:
            render_window.Render()
