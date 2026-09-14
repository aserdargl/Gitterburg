"""Stable tabbed command ribbon for the isolated CAD prototype."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QHBoxLayout, QTabWidget, QToolButton, QWidget

from .command_availability import command_availability
from .command_registry import COMMAND_TABS, CommandDefinition
from .constants import COMMAND_CIRCLE, COMMAND_RECTANGLE, RIBBON_HEIGHT
from .models import CommandContext, DocumentMode


class CommandRibbon(QTabWidget):
    """Expose CAD commands through stable context-sensitive tabs."""

    def __init__(self, callbacks: dict[str, Callable[[], None]]) -> None:
        super().__init__()
        self.setObjectName("CommandRibbon")
        self.setFixedHeight(RIBBON_HEIGHT)
        self._callbacks = callbacks
        self._buttons: dict[str, QToolButton] = {}
        self._tab_indices: dict[str, int] = {}
        self._build_tabs()

    def update_context(self, context: CommandContext) -> None:
        """Apply central availability rules and select the relevant tab."""
        availability = command_availability(context)
        for identifier, button in self._buttons.items():
            button.setEnabled(availability[identifier])
        self.setCurrentIndex(self._context_tab(context.mode))

    def set_active_tool(self, identifier: str | None) -> None:
        """Mark the active sketch drawing tool."""
        for command in (COMMAND_RECTANGLE, COMMAND_CIRCLE):
            self._buttons[command].setChecked(command == identifier)

    def _build_tabs(self) -> None:
        for tab_name, definitions in COMMAND_TABS.items():
            index = self.addTab(self._tab(definitions), tab_name)
            self._tab_indices[tab_name] = index

    def _tab(self, definitions: tuple[CommandDefinition, ...]) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(3)
        for definition in definitions:
            layout.addWidget(self._command_button(definition))
        layout.addStretch(1)
        return page

    def _command_button(self, definition: CommandDefinition) -> QToolButton:
        button = QToolButton()
        button.setObjectName("RibbonCommand")
        button.setText(definition.label)
        button.setToolTip(definition.tooltip)
        button.setCheckable(definition.identifier in (COMMAND_RECTANGLE, COMMAND_CIRCLE))
        button.clicked.connect(self._callbacks[definition.identifier])
        self._buttons[definition.identifier] = button
        return button

    def _context_tab(self, mode: DocumentMode) -> int:
        if mode is DocumentMode.SKETCH_EDIT:
            return self._tab_indices["Sketch"]
        if mode in (DocumentMode.SKETCH_READY, DocumentMode.SOLID):
            return self._tab_indices["3D Features"]
        return self._tab_indices["Sketch"]
