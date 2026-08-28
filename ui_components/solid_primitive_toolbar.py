"""Horizontal solid-primitive command strip below the main toolbar."""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFrame, QGroupBox, QHBoxLayout, QToolButton

from services.solid_primitive_constants import SOLID_BOX, SOLID_CYLINDER, SOLID_SPHERE
from .solid_primitive_icons import solid_primitive_icon
from .solid_primitive_toolbar_constants import (
    SOLID_COMMAND_ICON_SIZE,
    SOLID_COMMAND_SIZE,
    SOLID_GROUP_MARGIN,
    SOLID_GROUP_TITLE,
    SOLID_GROUP_TOP_MARGIN,
    SOLID_TOOLBAR_HEIGHT,
    SOLID_TOOLBAR_MARGIN,
    SOLID_TOOLBAR_SPACING,
)
from .workbench_styles import workbench_stylesheet


class SolidPrimitiveToolbar:
    """Build solid commands that target the shared feature workbench."""

    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> QFrame:
        """Build the left-aligned horizontal solid command cluster."""
        frame = QFrame()
        frame.setObjectName("SolidPrimitiveToolbar")
        frame.setFixedHeight(SOLID_TOOLBAR_HEIGHT)
        frame.setStyleSheet(workbench_stylesheet())
        layout = self._layout(frame)
        self._add_groups(layout, (self._solid_group(),))
        layout.addStretch(1)
        return frame

    def _layout(self, frame: QFrame) -> QHBoxLayout:
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(*(SOLID_TOOLBAR_MARGIN,) * 4)
        layout.setSpacing(SOLID_TOOLBAR_SPACING)
        return layout

    def _solid_group(self) -> QGroupBox:
        group = QGroupBox(SOLID_GROUP_TITLE)
        group.setObjectName("WorkbenchCommandGroup")
        layout = QHBoxLayout(group)
        layout.setContentsMargins(SOLID_GROUP_MARGIN, SOLID_GROUP_TOP_MARGIN, SOLID_GROUP_MARGIN, SOLID_GROUP_MARGIN)
        layout.setSpacing(SOLID_TOOLBAR_SPACING)
        for kind, tooltip in self._commands():
            layout.addWidget(self._button(kind, tooltip))
        return group

    def _add_groups(self, layout: QHBoxLayout, groups: tuple[QGroupBox, ...]) -> None:
        for index, group in enumerate(groups):
            if index:
                layout.addWidget(self._separator())
            layout.addWidget(group)

    @staticmethod
    def _separator() -> QFrame:
        separator = QFrame()
        separator.setObjectName("WorkbenchGroupSeparator")
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        return separator

    def _button(self, kind: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName("SolidPrimitiveCommand")
        button.setFixedSize(SOLID_COMMAND_SIZE, SOLID_COMMAND_SIZE)
        button.setIconSize(QSize(SOLID_COMMAND_ICON_SIZE, SOLID_COMMAND_ICON_SIZE))
        button.setIcon(solid_primitive_icon(kind))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(lambda _checked=False, value=kind: self._add_solid(value))
        return button

    def _add_solid(self, kind: str) -> None:
        workbench = getattr(self.app, "feature_workbench", None)
        if workbench is not None:
            workbench.add_solid(kind)

    @staticmethod
    def _commands() -> tuple[tuple[str, str], ...]:
        return ((SOLID_BOX, "Add Box"), (SOLID_CYLINDER, "Add Cylinder"), (SOLID_SPHERE, "Add Sphere"))
