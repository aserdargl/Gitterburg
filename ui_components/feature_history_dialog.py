"""Searchable model navigator for the shared workbench."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTreeWidget,
    QVBoxLayout, QWidget,
)

from ui_components.form_controls import KEEP_FORM_WIDTH

from .command_button import configure_command_button, refresh_command_button
from .command_bar_constants import COMMAND_DESTRUCTIVE
from .feature_workbench_constants import (
    FEATURE_HISTORY_DIALOG_HEIGHT, FEATURE_HISTORY_DIALOG_WIDTH,
    FEATURE_HISTORY_MIN_HEIGHT, FEATURE_HISTORY_MIN_WIDTH,
    FEATURE_TREE_LABEL, WORKBENCH_PANEL_MARGIN, WORKBENCH_PANEL_SPACING,
)
from .workbench_styles import workbench_stylesheet


class FeatureHistoryDialog(QDialog):
    """Browse model entries and act on the current selection."""

    def __init__(self, parent: QWidget, tree: QTreeWidget,
                 remove_callback: Callable[[], None],
                 select_active: Callable[[], None]) -> None:
        super().__init__(parent)
        self.tree = tree
        self.setWindowTitle(FEATURE_TREE_LABEL)
        self.setModal(False)
        self.setStyleSheet(workbench_stylesheet())
        self.resize(FEATURE_HISTORY_DIALOG_WIDTH, FEATURE_HISTORY_DIALOG_HEIGHT)
        self.setMinimumSize(FEATURE_HISTORY_MIN_WIDTH, FEATURE_HISTORY_MIN_HEIGHT)
        self.search = QLineEdit()
        self.search.setProperty(KEEP_FORM_WIDTH, True)
        self.search.setPlaceholderText("Search models, families or sources")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.summary = QLabel()
        self.summary.setObjectName("WorkbenchPaneTitle")
        self.empty_label = QLabel("No models. Use Add Feature to begin.")
        self.add_button = self._button("Add Feature")
        self.active_button = self._button("Show Active", select_active)
        self.remove_button = self._button("Remove", remove_callback)
        configure_command_button(self.remove_button, role=COMMAND_DESTRUCTIVE)
        self.remove_button.setEnabled(False)
        self._build_layout()

    @staticmethod
    def _button(label: str, callback=None) -> QPushButton:
        button = QPushButton(label)
        configure_command_button(button)
        if callback is not None:
            button.clicked.connect(callback)
        return button

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(WORKBENCH_PANEL_MARGIN,) * 4)
        layout.setSpacing(WORKBENCH_PANEL_SPACING)
        layout.addWidget(self.summary)
        layout.addWidget(self.search)
        actions = QHBoxLayout()
        actions.addWidget(self.add_button)
        actions.addWidget(self.active_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.empty_label)
        footer = QHBoxLayout()
        footer.addWidget(self._button("Expand All", self.tree.expandAll))
        footer.addWidget(self._button("Collapse All", self.tree.collapseAll))
        footer.addStretch(1)
        footer.addWidget(self.remove_button)
        layout.addLayout(footer)

    def open_window(self) -> None:
        """Show the navigator without interrupting editing in Properties."""
        refresh_command_button(self.add_button)
        self.apply_filter()
        self.show()
        self.raise_()
        self.activateWindow()

    def set_remove_enabled(self, enabled: bool, label: str) -> None:
        """Describe the actual removal target instead of offering fake undo."""
        self.remove_button.setEnabled(enabled)
        self.remove_button.setText(label)

    def refresh(self, count: int, has_active: bool) -> None:
        """Update model count and preserve the current search."""
        self.summary.setText(f"Models ({count})")
        self.active_button.setEnabled(has_active)
        self.apply_filter()

    def apply_filter(self, _text: str = "") -> None:
        """Filter models without switching the active viewport or editing target."""
        query = self.search.text().strip().casefold()
        root = self.tree.topLevelItem(0)
        visible = 0
        for index in range(root.childCount()):
            group = root.child(index)
            family_match = query in group.text(0).casefold()
            matches = 0
            for child_index in range(group.childCount()):
                item = group.child(child_index)
                text = " ".join(item.text(column) for column in range(self.tree.columnCount()))
                match = family_match or query in text.casefold()
                item.setHidden(not match)
                matches += int(match)
            group.setHidden(not matches)
            if query and matches:
                group.setExpanded(True)
            visible += matches
        selected = self.tree.currentItem()
        if selected is not None and selected.isHidden():
            self.tree.setCurrentItem(None)
        root.setExpanded(True)
        self.empty_label.setVisible(not visible)
        self.empty_label.setText("No matching models." if query else "No models. Use Add Feature to begin.")
