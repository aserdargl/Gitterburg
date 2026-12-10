from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QLayout, QVBoxLayout
from .section_header_painter import paint_section_header
from .section_header_constants import COMPACT_CARD_CONTENT_TOP, COMPACT_CARD_INSET

COMPACT_GROUP_SPACING = 3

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

    def __init__(self, title: str, parent=None, collapsed: bool = False, *, header_background: str | None = None) -> None:
        super().__init__("", parent)
        self._base_title = self._clean_title(title)
        self._expanded = not collapsed
        self._collapsed_visibility = {}
        self._header_hovered = False
        self._header_background = header_background
        self._compact_header = False
        self._content_panel = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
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

    def use_compact_header(self) -> None:
        """Use the inspector's compact heading and spacing."""
        if self._compact_header:
            return
        self._compact_header = True
        self.content_layout().setSpacing(COMPACT_GROUP_SPACING)
        self._update_section_height(self.isChecked())
        self.updateGeometry()
        self.update()

    def minimumSizeHint(self):
        """Size from controls instead of letting a long native title widen the page."""
        hint = super().minimumSizeHint()
        layout = self.layout()
        if layout is not None:
            hint.setWidth(layout.minimumSize().width())
        return hint

    def mousePressEvent(self, event) -> None:
        """Toggle the group when the title area is clicked."""
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < self._header_height():
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.setChecked(not self.isChecked())
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        """Render the shared disclosure strip instead of the native group title."""
        paint_section_header(self, self._base_title, self._header_hovered, compact=self._compact_header,
                             header_background=self._header_background)

    def mouseMoveEvent(self, event) -> None:
        """Highlight only the clickable header without changing its dimensions."""
        self._header_hovered = event.position().y() < self._header_height()
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._header_hovered else Qt.CursorShape.ArrowCursor)
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        """Clear the header highlight when the pointer leaves the group."""
        self._header_hovered = False
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        """Let keyboard users expand and collapse the focused parameter section."""
        # Child editors propagate Enter after committing their value.
        if self.hasFocus() and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.setChecked(not self.isChecked())
            event.accept()
            return
        super().keyPressEvent(event)

    def _sync_collapsed_state(self, expanded: bool) -> None:
        self._apply_title()
        self._set_layout_visible(self.content_layout(), bool(expanded))
        if self._content_panel is not None:
            self._content_panel.setVisible(expanded)
        self._update_section_height(expanded)
        self.updateGeometry()

    def content_layout(self):
        if self._content_panel is not None:
            return self._content_panel.content.layout()
        return self.layout()

    def wrap_content(self, panel) -> None:
        """Keep the header in place while a panel manages the form below it."""
        panel.content.setLayout(self.layout())
        panel.content.layout().setContentsMargins(0, 0, 0, 0)
        self._content_panel = panel
        outer = QVBoxLayout()
        outer.setSpacing(0)
        super().setLayout(outer)
        outer.addWidget(panel)
        self.sync_collapsed_state()

    def _update_section_height(self, expanded: bool) -> None:
        height = self._header_height()
        left = COMPACT_CARD_INSET if self._compact_header else COLLAPSIBLE_GROUP_LAYOUT_MARGIN_LEFT
        right = COMPACT_CARD_INSET if self._compact_header else COLLAPSIBLE_GROUP_LAYOUT_MARGIN_RIGHT
        bottom = COMPACT_CARD_INSET if self._compact_header else COLLAPSIBLE_GROUP_LAYOUT_MARGIN_BOTTOM
        expanded_top = COMPACT_CARD_CONTENT_TOP if self._compact_header else COLLAPSIBLE_GROUP_LAYOUT_MARGIN_TOP
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(left, expanded_top if expanded else height, right, bottom if expanded else 0)
        self.setMinimumHeight(0 if expanded else height)
        self.setMaximumHeight(COLLAPSIBLE_GROUP_EXPANDED_MAX_HEIGHT if expanded else height)

    def _header_height(self) -> int:
        return COMPACT_CARD_CONTENT_TOP if self._compact_header else COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT

    def _apply_title(self) -> None:
        super().setTitle(f"{self._title_marker()}  {self._base_title}")
        self.setContentsMargins(0, 0, 0, 0)
        self.setAccessibleName(self._base_title)
        self.update()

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
            if not visible:
                self._collapsed_visibility.setdefault(widget, not widget.isHidden())
                widget.hide()
            elif widget in self._collapsed_visibility:
                widget.setVisible(self._collapsed_visibility.pop(widget))
        self._set_layout_visible(item.layout(), visible)


class StaticSectionGroupBox(QGroupBox):
    """Use the shared inspector heading for an always-visible section."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__("", parent)
        self._section_title = title
        self._compact_header = False
        self.setAccessibleName(title)
        self.setLayout(create_collapsible_group_layout())

    def setTitle(self, title: str) -> None:
        self._section_title = title
        self.setAccessibleName(title)
        self.update()

    def paintEvent(self, event) -> None:
        paint_section_header(self, self._section_title, False, show_arrow=False, compact=self._compact_header)

    def use_compact_header(self) -> None:
        """Match other self-framed sections inside the compact inspector."""
        if self._compact_header:
            return
        self._compact_header = True
        inset = COMPACT_CARD_INSET
        self.layout().setContentsMargins(inset, COMPACT_CARD_CONTENT_TOP, inset, inset)
        self.layout().setSpacing(COMPACT_GROUP_SPACING)
        self.updateGeometry()
        self.update()


def create_collapsible_group_box(title: str, parent=None, collapsed: bool = False) -> CollapsibleGroupBox:
    """Create the standard collapsible group container for mode pages."""
    group = CollapsibleGroupBox(title, parent, collapsed)
    if parent is not None and getattr(parent, "_gitterburg_inspector_min_font_pt", None):
        # Normalize the group rule before Qt has a subtree to repolish.
        from .inspector_typography import enforce_inspector_font

        enforce_inspector_font(group)
    return group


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
