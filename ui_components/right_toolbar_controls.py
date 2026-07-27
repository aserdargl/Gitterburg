"""Reusable controls and layout helpers for the preview toolbar."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QGroupBox, QPushButton, QSizePolicy

from constants import C_BG_PANEL


RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME = "rightToolbarControls"
RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 6
RIGHT_TOOLBAR_SCROLL_OBJECT_NAME = "rightToolbarScroll"


def right_toolbar_background_style() -> str:
    """Return the shared background rule for preview-toolbar widgets."""
    return (
        f"QScrollArea#{RIGHT_TOOLBAR_SCROLL_OBJECT_NAME} {{ background: {C_BG_PANEL}; border: none; }}"
        f"QScrollArea#{RIGHT_TOOLBAR_SCROLL_OBJECT_NAME} > QWidget {{ background: {C_BG_PANEL}; }}"
        f"QWidget#{RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME} {{ background: {C_BG_PANEL}; }}"
    )


class ClickableGroupBox(QGroupBox):
    """Group box whose title opens its contextual settings action."""

    def __init__(self, title: str, title_callback, parent=None):
        super().__init__(title, parent)
        self._title_callback = title_callback
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 20:
            self._title_callback(self.mapToGlobal(event.position().toPoint()))
            event.accept()
            return
        super().mousePressEvent(event)


class CameraViewButton(QPushButton):
    """Camera button with a context menu for configurable default views."""

    def __init__(self, owner, view_name: str):
        super().__init__(view_name)
        self._owner = owner
        self._view_name = view_name
        if view_name in {"Front", "R-Side", "Top"}:
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(self._show_default_menu)

    def _show_default_menu(self, pos) -> None:
        self._owner.show_camera_default_menu(self._view_name, self, pos)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._view_name in {"Front", "R-Side", "Top"} and event.button() == Qt.MouseButton.RightButton:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self._view_name in {"Front", "R-Side", "Top"}:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().contextMenuEvent(event)


def fit_group_box_to_contents(group: QGroupBox) -> None:
    """Keep a compact toolbar group at its natural content height."""
    group.ensurePolished()
    group.layout().activate()
    height = group.sizeHint().height()
    group.setMinimumHeight(height)
    group.setMaximumHeight(height)
    group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
