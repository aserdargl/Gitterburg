from __future__ import annotations

from PySide6.QtWidgets import QGroupBox, QLayout, QVBoxLayout

from constants import (
    COLLAPSIBLE_GROUP_COLLAPSED_TITLE_PREFIX,
    COLLAPSIBLE_GROUP_EXPANDED_TITLE_PREFIX,
    COLLAPSIBLE_GROUP_EXPANDED_MAX_HEIGHT,
    COLLAPSIBLE_GROUP_INDICATOR_STYLE,
    COLLAPSIBLE_GROUP_LAYOUT_MARGIN_BOTTOM,
    COLLAPSIBLE_GROUP_LAYOUT_MARGIN_LEFT,
    COLLAPSIBLE_GROUP_LAYOUT_MARGIN_RIGHT,
    COLLAPSIBLE_GROUP_LAYOUT_MARGIN_TOP,
    COLLAPSIBLE_GROUP_LAYOUT_SPACING,
    COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT,
)


class CollapsibleGroupBox(QGroupBox):
    """A shared mode-page group box that can hide or reveal its contents."""

    def __init__(self, title: str, parent=None, collapsed: bool = False) -> None:
        super().__init__("", parent)
        self._base_title = self._clean_title(title)
        self._expanded = not collapsed
        self.setCheckable(False)
        self.setStyleSheet(COLLAPSIBLE_GROUP_INDICATOR_STYLE)
        self.toggled.connect(self._sync_collapsed_state)
        self.setLayout(create_collapsible_group_layout())
        self._sync_collapsed_state(self._expanded)

    def setTitle(self, title: str) -> None:
        """Update the visible title while preserving the collapse indicator."""
        self._base_title = self._clean_title(title)
        self._apply_title()

    def setChecked(self, checked: bool) -> None:
        """Set whether the group contents are visible."""
        expanded = bool(checked)
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self.toggled.emit(expanded)

    def isChecked(self) -> bool:
        """Return whether the group contents are visible."""
        return bool(self._expanded)

    def setLayout(self, layout: QLayout) -> None:
        """Attach a layout and sync its children with the expanded state."""
        super().setLayout(layout)
        self._sync_collapsed_state(self.isChecked())

    def sync_collapsed_state(self) -> None:
        """Apply the current expanded state to newly added layout items."""
        self._sync_collapsed_state(self.isChecked())

    def mousePressEvent(self, event) -> None:
        """Toggle the group when the title area is clicked."""
        if event.position().y() <= COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT:
            self.setChecked(not self.isChecked())
            return
        super().mousePressEvent(event)

    def _sync_collapsed_state(self, expanded: bool) -> None:
        self._apply_title()
        self._set_layout_visible(self.layout(), bool(expanded))
        self.setMaximumHeight(COLLAPSIBLE_GROUP_EXPANDED_MAX_HEIGHT if expanded else self.minimumSizeHint().height())
        self.updateGeometry()

    def _apply_title(self) -> None:
        super().setTitle(f"{self._base_title} {self._title_marker()}")

    def _title_marker(self) -> str:
        return COLLAPSIBLE_GROUP_EXPANDED_TITLE_PREFIX if self.isChecked() else COLLAPSIBLE_GROUP_COLLAPSED_TITLE_PREFIX

    @staticmethod
    def _clean_title(title: str) -> str:
        text = str(title).strip()
        for prefix in (COLLAPSIBLE_GROUP_EXPANDED_TITLE_PREFIX, COLLAPSIBLE_GROUP_COLLAPSED_TITLE_PREFIX):
            if text.startswith(prefix):
                return text[len(prefix):].strip()
            if text.endswith(prefix):
                return text[:-len(prefix)].strip()
        return text

    def _set_layout_visible(self, layout: QLayout | None, visible: bool) -> None:
        if layout is None:
            return
        for index in range(layout.count()):
            self._set_item_visible(layout.itemAt(index), visible)

    def _set_item_visible(self, item, visible: bool) -> None:
        widget = item.widget()
        if widget is not None:
            widget.setVisible(visible)
        self._set_layout_visible(item.layout(), visible)


def create_collapsible_group_box(title: str, parent=None, collapsed: bool = False) -> CollapsibleGroupBox:
    """Create the standard collapsible group container for mode pages."""
    return CollapsibleGroupBox(title, parent, collapsed)


def create_collapsible_group_layout() -> QVBoxLayout:
    """Create the compact default layout used by collapsible groups."""
    layout = QVBoxLayout()
    layout.setContentsMargins(
        COLLAPSIBLE_GROUP_LAYOUT_MARGIN_LEFT,
        COLLAPSIBLE_GROUP_LAYOUT_MARGIN_TOP,
        COLLAPSIBLE_GROUP_LAYOUT_MARGIN_RIGHT,
        COLLAPSIBLE_GROUP_LAYOUT_MARGIN_BOTTOM,
    )
    layout.setSpacing(COLLAPSIBLE_GROUP_LAYOUT_SPACING)
    return layout
