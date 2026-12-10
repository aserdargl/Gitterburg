"""A one-row command surface that fits compact desktop windows."""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton

from services.generation_format import GENERATION_FORMAT_BUTTON_TEXT
from .command_bar_constants import (
    COMMAND_BAR_NAME, COMMAND_BUTTON_PROPERTY, COMMAND_COMPACT_BREAKPOINT, COMMAND_FONT_PX, COMMAND_FONT_FAMILY,
    COMMAND_COMPACT_WIDTH_REDUCTION, COMMAND_MENU_PADDING, COMMAND_MINIMUM_WIDTH,
    COMMAND_TEXT_PADDING, COMMAND_WIDTH_PROPERTY, COMMAND_TEXT_OPTIONS_PROPERTY,
    COMMAND_BAR_COMPACT_SPACING, COMMAND_BAR_NARROW_WIDTH, COMMAND_FORMAT_NARROW_WIDTH,
    COMMAND_FORMAT_LABEL_PROPERTY,
)


class CommandBar(QFrame):
    """Keep all bottom commands accessible when the desktop window is narrowed."""

    def __init__(self):
        super().__init__()
        self.setObjectName(COMMAND_BAR_NAME)

    def event(self, event):
        """Reflow command footprints after resize or mode-dependent visibility changes."""
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest, QEvent.Type.Show):
            self._fit_commands()
        return super().event(event)

    def _fit_commands(self):
        compact = self.width() < COMMAND_COMPACT_BREAKPOINT
        narrow = self.width() < COMMAND_BAR_NARROW_WIDTH
        for layout in self.findChildren(QHBoxLayout):
            spacing = layout.property("commandNormalSpacing")
            if spacing is None:
                spacing = layout.spacing()
                layout.setProperty("commandNormalSpacing", spacing)
            compact_spacing = 1 if narrow else COMMAND_BAR_COMPACT_SPACING
            target = min(spacing, compact_spacing) if compact else spacing
            if layout.spacing() != target:
                layout.setSpacing(target)
        for button in self.findChildren(QPushButton):
            if button.property(COMMAND_BUTTON_PROPERTY):
                if (format_label := button.property(COMMAND_FORMAT_LABEL_PROPERTY)) and button.property("commandNarrow") != narrow:
                    button.setProperty("commandNarrow", narrow)
                    set_command_format_label(button, format_label)
                full = button.property("commandFullLabel")
                if full:
                    short = {"Add Feature": "Add", "Feature Tree": "Tree", "Select Surface": "Select",
                             "Auto Mesh": "Auto", "Output": "Out"}.get(full, full)
                    label = short if compact else full
                    if button.text() != label:
                        button.setText(label)
                if button.property("commandCompact") != compact:
                    button.setProperty("commandCompact", compact)
                target = command_button_width(button, compact)
                if button.minimumWidth() != target or button.maximumWidth() != target:
                    button.setFixedWidth(target)


def retain_command_slot(widget):
    """Keep a command's footprint while its workspace hides it."""
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)


def command_button_width(button, compact):
    """Measure a stable text-safe footprint at the command surface font size."""
    if button.property("commandNarrow"):
        return COMMAND_FORMAT_NARROW_WIDTH
    preferred = button.property(COMMAND_WIDTH_PROPERTY)
    reduction = COMMAND_COMPACT_WIDTH_REDUCTION if compact else 0
    font = QFont(COMMAND_FONT_FAMILY)
    font.setPixelSize(COMMAND_FONT_PX)
    labels = button.property(COMMAND_TEXT_OPTIONS_PROPERTY) or (button.text(),)
    text_width = max(QFontMetrics(font).horizontalAdvance(text) for text in labels) + COMMAND_TEXT_PADDING
    if button.menu() is not None:
        text_width += COMMAND_MENU_PADDING
    if button.property("commandFixedSlot"):
        return preferred
    if compact and button.property("commandFullLabel") in {"Feature Tree", "Select Surface"}:
        return max(54, text_width)
    return max(COMMAND_MINIMUM_WIDTH, text_width, preferred - reduction)


def set_command_format_label(button, label):
    """Keep the full format label accessible when the command row is narrow."""
    full = GENERATION_FORMAT_BUTTON_TEXT.format(label=label)
    button.setProperty(COMMAND_FORMAT_LABEL_PROPERTY, label)
    button.setAccessibleName(full)
    button.setText(label if button.property("commandNarrow") else full)

