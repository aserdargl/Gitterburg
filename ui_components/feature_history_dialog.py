"""Feature operation history window for the shared workbench."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QTreeWidget, QVBoxLayout, QWidget

from .feature_workbench_constants import (
    FEATURE_HISTORY_DIALOG_HEIGHT,
    FEATURE_HISTORY_DIALOG_WIDTH,
    FEATURE_HISTORY_LABEL,
    FEATURE_TREE_LABEL,
    FEATURE_UNDO_LABEL,
    WORKBENCH_PANEL_MARGIN,
    WORKBENCH_PANEL_SPACING,
)
from .workbench_styles import workbench_stylesheet


class FeatureHistoryDialog(QDialog):
    """Display committed feature operations and undo the selected entry."""

    def __init__(
        self, parent: QWidget, tree: QTreeWidget, undo_callback: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._undo_callback = undo_callback
        self.setWindowTitle(FEATURE_TREE_LABEL)
        self.setModal(False)
        self.setStyleSheet(workbench_stylesheet())
        self.resize(FEATURE_HISTORY_DIALOG_WIDTH, FEATURE_HISTORY_DIALOG_HEIGHT)
        self.undo_button = self._build_undo_button()
        self._build_layout(tree)

    def open_window(self) -> None:
        """Show and foreground the reusable operation-history window."""
        self.show()
        self.raise_()
        self.activateWindow()

    def set_undo_enabled(self, enabled: bool) -> None:
        """Enable undo only for a reversible selected operation."""
        self.undo_button.setEnabled(enabled)

    def _build_layout(self, tree: QTreeWidget) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(WORKBENCH_PANEL_MARGIN,) * 4)
        layout.setSpacing(WORKBENCH_PANEL_SPACING)
        layout.addWidget(self._build_title())
        layout.addWidget(tree, 1)
        layout.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignLeft)

    @staticmethod
    def _build_title() -> QLabel:
        label = QLabel(FEATURE_HISTORY_LABEL)
        label.setObjectName("WorkbenchPaneTitle")
        return label

    def _build_undo_button(self) -> QPushButton:
        button = QPushButton(FEATURE_UNDO_LABEL)
        button.setObjectName("WorkbenchCommand")
        button.setEnabled(False)
        button.clicked.connect(self._undo_callback)
        return button
