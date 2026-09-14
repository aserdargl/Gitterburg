"""Feature tree panel for the isolated CAD prototype."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .models import FeatureRecord


class FeatureTreePanel(QWidget):
    """Display origin planes and ordered document features."""

    def __init__(self) -> None:
        super().__init__()
        self._feature_items: dict[str, QTreeWidgetItem] = {}
        self._build_ui()

    def sync_features(self, features: list[FeatureRecord]) -> None:
        """Synchronize visible feature items with document history."""
        for item in features:
            if item.identifier not in self._feature_items:
                self._append_feature(item)
        valid = {item.identifier for item in features}
        self._remove_missing_features(valid)

    def selected_identifier(self) -> str | None:
        """Return the selected feature or origin-plane identifier."""
        selected = self.tree.selectedItems()
        return selected[0].data(0, Qt.ItemDataRole.UserRole) if selected else None

    def select_feature(self, identifier: str) -> None:
        """Select a feature by its stable identifier."""
        item = self._feature_items.get(identifier)
        if item is not None:
            self.tree.setCurrentItem(item)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        layout.addWidget(self._title())
        layout.addWidget(self._build_tree(), 1)

    def _title(self) -> QLabel:
        label = QLabel("FeatureManager")
        label.setObjectName("PaneTitle")
        return label

    def _build_tree(self) -> QTreeWidget:
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.root = QTreeWidgetItem(["Part1"])
        self.tree.addTopLevelItem(self.root)
        self._append_origin()
        self.root.setExpanded(True)
        return self.tree

    def _append_origin(self) -> None:
        origin = QTreeWidgetItem(self.root, ["Origin"])
        for plane in ("XY Plane", "YZ Plane", "XZ Plane"):
            item = QTreeWidgetItem(origin, [plane])
            item.setData(0, Qt.ItemDataRole.UserRole, f"plane:{plane[:2].lower()}")
        origin.setExpanded(True)
        self.tree.setCurrentItem(origin.child(0))

    def _append_feature(self, feature: FeatureRecord) -> None:
        item = QTreeWidgetItem(self.root, [feature.name])
        item.setData(0, Qt.ItemDataRole.UserRole, feature.identifier)
        item.setToolTip(0, feature.feature_type)
        self._feature_items[feature.identifier] = item
        self.root.setExpanded(True)

    def _remove_missing_features(self, valid: set[str]) -> None:
        for identifier in tuple(self._feature_items):
            if identifier not in valid:
                item = self._feature_items.pop(identifier)
                self.root.removeChild(item)

