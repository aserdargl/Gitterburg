"""Reusable controls and layout helpers for the preview toolbar."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QMouseEvent
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QGroupBox, QPushButton

from constants import C_BG_PANEL
from resources import image_asset_path

from .button_styles import ButtonFamily, set_button_family, viewport_toolbar_button_style
from .compact_button_tooltips import set_button_purpose
from .datenburg_theme import _update_button_shadow
from .render_camera_constants import CAMERA_VIEW_BUTTON_HEIGHT, CAMERA_VIEW_ICON_SIZE


RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME = "rightToolbarControls"
RIGHT_TOOLBAR_GROUP_TOP_MARGIN = 6
RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 4
RIGHT_TOOLBAR_SCROLL_OBJECT_NAME = "rightToolbarScroll"


def configure_toolbar_button(button: QPushButton, width: int) -> None:
    """Reserve a fixed face and add the compact command shadow."""
    button.setFixedSize(width, CAMERA_VIEW_BUTTON_HEIGHT)
    button.setProperty("viewportToolbarButton", True)
    button.setProperty("_gitterburg_3d_button", True)
    button.setProperty("subtleButtonShadowEnabled", True)
    button.setProperty("subtleButtonShadowConnected", True)
    shadow = QGraphicsDropShadowEffect(button)
    shadow.setBlurRadius(2)
    shadow.setOffset(0, 1)
    shadow.setColor(QColor(15, 23, 42, 28))
    button.setGraphicsEffect(shadow)
    _update_button_shadow(button)
    button.pressed.connect(lambda: _update_button_shadow(button, pressed=True))
    button.released.connect(lambda: _update_button_shadow(button))


def configure_camera_button(button: QPushButton, icon: str, purpose: str, width: int, *, primary: bool = False) -> None:
    """Use an icon-only face while exposing the camera action to assistive tools."""
    configure_toolbar_button(button, width)
    set_button_family(button, ButtonFamily.VIEW_TOOL)
    set_button_purpose(button, purpose)
    button.setIcon(QIcon(str(image_asset_path(icon))))
    button.setIconSize(QSize(CAMERA_VIEW_ICON_SIZE, CAMERA_VIEW_ICON_SIZE))
    button.setStyleSheet(viewport_toolbar_button_style(primary=primary))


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
        super().__init__()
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
