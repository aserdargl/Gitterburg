"""Reusable controls and layout helpers for the preview toolbar."""

from __future__ import annotations

from PySide6.QtCore import QMargins, QSize, QTimer, Qt
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtWidgets import QGroupBox, QPushButton, QScrollArea

from constants import C_BG_PANEL
from resources import image_asset_path

from .button_styles import ButtonFamily, set_button_family, viewport_toolbar_button_style
from .compact_button_tooltips import set_button_purpose
from .desktop_button_appearance import configure_button_shadow
from .render_camera_constants import CAMERA_VIEW_BUTTON_HEIGHT, CAMERA_VIEW_ICON_SIZE


RIGHT_TOOLBAR_CONTROLS_OBJECT_NAME = "rightToolbarControls"
RIGHT_TOOLBAR_GROUP_SIDE_MARGIN = 3
RIGHT_TOOLBAR_GROUP_TOP_MARGIN = 7
RIGHT_TOOLBAR_GROUP_BOTTOM_MARGIN = 7
RIGHT_TOOLBAR_DISPLAY_BOTTOM_MARGIN = 8
RIGHT_TOOLBAR_SCROLL_OBJECT_NAME = "rightToolbarScroll"


class RightToolbarScrollArea(QScrollArea):
    """Keep the preview buttons within reach when the viewport is short."""

    def __init__(self, group_layouts):
        super().__init__()
        self._group_margins = [(layout, layout.contentsMargins()) for layout in group_layouts]
        self._margin_update = QTimer(self)
        self._margin_update.setSingleShot(True)
        self._margin_update.timeout.connect(self._fit_group_margins)
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self._margin_update.start(0))

    def resizeEvent(self, event):
        self._fit_group_margins(event.size().height())
        super().resizeEvent(event)
        self._margin_update.start(0)

    def _fit_group_margins(self, viewport_height=None) -> None:
        content = self.widget()
        if content is None:
            return
        current_insets = sum(layout.contentsMargins().top() + layout.contentsMargins().bottom()
                             for layout, _ in self._group_margins)
        standard_insets = sum(margin.top() + margin.bottom() for _, margin in self._group_margins)
        if viewport_height is None:
            viewport_height = self.viewport().height()
        available_insets = viewport_height - content.minimumSizeHint().height() + current_insets
        # Display needs one extra pixel below its last button for the shadow.
        compact_insets = 8 * len(self._group_margins) + 1
        compact_margin = 4 if available_insets >= compact_insets else 1
        changed = False
        for layout, margin in self._group_margins:
            target = margin
            if available_insets < standard_insets:
                display_inset = int(margin.bottom() == RIGHT_TOOLBAR_DISPLAY_BOTTOM_MARGIN)
                target = QMargins(margin.left(), compact_margin, margin.right(), compact_margin + display_inset)
            if layout.contentsMargins() != target:
                layout.setContentsMargins(target)
                changed = True
        if changed:
            content.layout().activate()


def configure_toolbar_button(button: QPushButton, width: int) -> None:
    """Reserve a fixed face and add the compact command shadow."""
    button.setFixedSize(width, CAMERA_VIEW_BUTTON_HEIGHT)
    button.setProperty("viewportToolbarButton", True)
    configure_button_shadow(button)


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
