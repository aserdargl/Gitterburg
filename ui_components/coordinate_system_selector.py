"""Compact icon-only coordinate-system selector."""

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from .button_styles import ButtonFamily, coordinate_icon_button_style, set_button_family
from .compact_button_tooltips import set_button_purpose
from .icon_button_constants import (
    COORDINATE_ICON_BUTTON_SIZE,
    COORDINATE_ICON_SIZE,
    COORDINATE_SELECTOR_SPACING,
    COORDINATE_SYSTEM_PROPERTY,
    COORDINATE_SYSTEM_ICONS,
    ICON_BUTTON_MARKER,
)
from .icon_catalog import load_icon


class CoordinateSystemSelector(QWidget):
    """Display the available coordinate systems as an exclusive icon strip."""

    systemChanged = Signal(str)

    def __init__(self, labels: dict[str, str], active_system: str) -> None:
        super().__init__()
        self._labels = dict(labels)
        self._buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._build_buttons()
        self.set_current_system(active_system)

    def current_system(self) -> str:
        """Return the selected coordinate-system key."""
        checked = self._group.checkedButton()
        return str(checked.property(COORDINATE_SYSTEM_PROPERTY)) if checked else "cartesian"

    def set_current_system(self, system: str) -> None:
        """Select a coordinate system without emitting a user-change event."""
        target = self._buttons.get(system, self._buttons["cartesian"])
        target.setChecked(True)

    def refresh_labels(self, labels: dict[str, str]) -> None:
        """Refresh localized tooltips and accessible names."""
        self._labels = dict(labels)
        for system, button in self._buttons.items():
            set_button_purpose(button, self._purpose(system))

    def refresh_style(self) -> None:
        """Reapply the shared icon-selector style."""
        for button in self._buttons.values():
            button.setStyleSheet(coordinate_icon_button_style())

    def button(self, system: str) -> QPushButton:
        """Return a coordinate button for focused tests and UI integrations."""
        return self._buttons[system]

    def _build_buttons(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COORDINATE_SELECTOR_SPACING)
        for system in COORDINATE_SYSTEM_ICONS:
            layout.addWidget(self._create_button(system))

    def _create_button(self, system: str) -> QPushButton:
        button = QPushButton()
        button.setCheckable(True)
        button.setFixedSize(COORDINATE_ICON_BUTTON_SIZE, COORDINATE_ICON_BUTTON_SIZE)
        button.setIcon(load_icon(COORDINATE_SYSTEM_ICONS[system]))
        button.setIconSize(QSize(COORDINATE_ICON_SIZE, COORDINATE_ICON_SIZE))
        return self._finish_button(button, system)

    def _finish_button(self, button: QPushButton, system: str) -> QPushButton:
        button.setProperty(ICON_BUTTON_MARKER, True)
        button.setProperty(COORDINATE_SYSTEM_PROPERTY, system)
        set_button_family(button, ButtonFamily.COORDINATE_OPTION)
        set_button_purpose(button, self._purpose(system))
        button.setStyleSheet(coordinate_icon_button_style())
        button.clicked.connect(lambda _checked=False, key=system: self.systemChanged.emit(key))
        self._group.addButton(button)
        self._buttons[system] = button
        return button

    def _purpose(self, system: str) -> str:
        return self._labels.get(system, system)


def create_mode_text_toggle(label: str, purpose: str, *, checked_color: str | None = None) -> QPushButton:
    """Build a labeled mode button with a visible checked state."""
    button = QPushButton(label)
    button.setCheckable(True)
    button.setFixedSize(max(40, button.fontMetrics().horizontalAdvance(label) + 16), 25)
    button.setProperty("_gitterburg_keep_button_size", True)
    set_button_family(button, ButtonFamily.COORDINATE_OPTION)
    set_button_purpose(button, purpose)
    button.setStyleSheet(coordinate_icon_button_style(checked_color=checked_color))
    return button
