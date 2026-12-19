"""Compact element tree for committed Texture Studio operations."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from services.texture.operation_node import TextureOperationNode
from ui_components.button_styles import ButtonFamily, configure_texture_command, set_button_family
from ui_components.texture_studio_constants import (
    TEXTURE_OPERATION_TREE_ACTION_HEIGHT,
    TEXTURE_OPERATION_TREE_ACTION_WIDTH,
    TEXTURE_BUTTON_FONT_PX,
    TEXTURE_OPERATION_TREE_COLUMN_WIDTH,
    TEXTURE_OPERATION_TREE_HEIGHT,
)

NodeCallback = Callable[[str], None]
DeleteCallback = Callable[[tuple[str, ...]], None]


class TextureOperationTreeWidget(QWidget):
    """Present operation nodes and route selected-node commands."""

    def __init__(
        self,
        edit_callback: NodeCallback,
        delete_callback: DeleteCallback,
        undo_callback: NodeCallback,
        parent=None,
        *,
        show_actions: bool = True,
        numbered_steps: bool = False,
    ) -> None:
        super().__init__(parent)
        self._edit_callback = edit_callback
        self._delete_callback = delete_callback
        self._undo_callback = undo_callback
        self._nodes: dict[str, TextureOperationNode] = {}
        self._cursor = -1
        self._is_tr = False
        self._show_actions = show_actions
        self._numbered_steps = numbered_steps
        self._tree = self._build_tree()
        self._buttons = self._build_buttons()
        self._build_layout()
        self._tree_menu = QMenu(self._tree)
        self._edit_action = self._tree_menu.addAction("Edit", self._buttons["edit"].click)
        self._delete_action = self._tree_menu.addAction("Delete", self._buttons["delete"].click)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._show_tree_menu)
        self._tree.itemSelectionChanged.connect(self._sync_buttons)

    def _show_tree_menu(self, position) -> None:
        item = self._tree.itemAt(position)
        if item is None or item.data(0, Qt.ItemDataRole.UserRole) not in self._nodes:
            return
        if not item.isSelected():
            self._tree.setCurrentItem(item)
        self._edit_action.setText(self._buttons["edit"].text())
        self._edit_action.setEnabled(self._buttons["edit"].isEnabled())
        self._delete_action.setText(self._buttons["delete"].text())
        self._tree_menu.popup(self._tree.viewport().mapToGlobal(position))

    def set_language(self, is_tr: bool) -> None:
        """Update tree headers and commands without rebuilding the page."""
        self._is_tr = bool(is_tr)
        headers = ["Unsur", "Durum"] if self._is_tr else ["Element", "State"]
        labels = ("Duzenle", "Sil", "Geri Al") if self._is_tr else ("Edit", "Delete", "Undo")
        self._tree.setHeaderLabels(headers)
        for button, label in zip(self._buttons.values(), labels):
            button.setText(label)
        self.set_operations(tuple(self._nodes.values()), self._cursor)

    def set_operations(self, nodes: tuple[TextureOperationNode, ...], cursor: int) -> None:
        """Replace visible nodes while preserving selected identifiers."""
        selected = self.selected_identifiers()
        self._nodes = {node.identifier: node for node in nodes}
        self._cursor = cursor
        self._tree.clear()
        root_label = "Govde" if self._is_tr else "Body"
        base_label = "Temel" if self._is_tr else "Base"
        root = QTreeWidgetItem(self._tree, [root_label, base_label])
        for index, node in enumerate(nodes):
            self._append_node(root, node, index)
        root.setExpanded(True)
        self._restore_selection(selected)
        self._sync_buttons()

    def selected_identifier(self) -> str | None:
        """Return the sole selected operation identifier."""
        identifiers = self.selected_identifiers()
        return identifiers[0] if len(identifiers) == 1 else None

    def selected_identifiers(self) -> tuple[str, ...]:
        """Return selected operation identifiers in dependency order."""
        selected = {
            str(item.data(0, Qt.ItemDataRole.UserRole))
            for item in self._tree.selectedItems()
            if item.data(0, Qt.ItemDataRole.UserRole)
        }
        return tuple(identifier for identifier in self._nodes if identifier in selected)

    def _build_tree(self) -> QTreeWidget:
        tree = QTreeWidget(self)
        tree.setHeaderLabels(["Element", "State"])
        tree.setFixedHeight(TEXTURE_OPERATION_TREE_HEIGHT)
        tree.setColumnWidth(0, TEXTURE_OPERATION_TREE_COLUMN_WIDTH)
        tree.setRootIsDecorated(True)
        tree.setAlternatingRowColors(True)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        return tree

    def _build_buttons(self) -> dict[str, QPushButton]:
        buttons = {name: QPushButton(label, self) for name, label in (("edit", "Edit"), ("delete", "Delete"), ("undo", "Undo"))}
        for name, button in buttons.items():
            button.setFixedSize(TEXTURE_OPERATION_TREE_ACTION_WIDTH, TEXTURE_OPERATION_TREE_ACTION_HEIGHT)
            set_button_family(button, ButtonFamily.NEUTRAL_ACTION)
            configure_texture_command(button, TEXTURE_BUTTON_FONT_PX, destructive=name == "delete")
            button.clicked.connect(lambda _checked=False, action=name: self._dispatch(action))
        return buttons

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        actions.setSpacing(4)
        for button in self._buttons.values():
            actions.addWidget(button)
        actions.addStretch()
        layout.addWidget(self._tree)
        layout.addLayout(actions)
        for button in self._buttons.values():
            button.setVisible(self._show_actions)

    def _append_node(self, root: QTreeWidgetItem, node: TextureOperationNode, index: int) -> None:
        statuses = ("Guncel", "Uygulandi", "Geri Alindi") if self._is_tr else ("Current", "Applied", "Undone")
        status = statuses[0] if index == self._cursor else (statuses[1] if index < self._cursor else statuses[2])
        title = f"{index + 1}. {node.descriptor.title}" if self._numbered_steps else node.descriptor.title
        item = QTreeWidgetItem(root, [title, status])
        item.setToolTip(0, title)
        item.setData(0, Qt.ItemDataRole.UserRole, node.identifier)
        if index > self._cursor:
            item.setForeground(0, Qt.GlobalColor.gray)

    def _restore_selection(self, identifiers: tuple[str, ...]) -> None:
        if not identifiers:
            return
        selected = set(identifiers)
        for item in self._all_items():
            identifier = item.data(0, Qt.ItemDataRole.UserRole)
            item.setSelected(identifier in selected)

    def _all_items(self):
        iterator = self._tree.invisibleRootItem()
        root = iterator.child(0)
        return (root.child(index) for index in range(root.childCount())) if root is not None else ()

    def _sync_buttons(self) -> None:
        identifiers = self.selected_identifiers()
        identifier = self.selected_identifier()
        node = self._nodes.get(identifier or "")
        index = list(self._nodes).index(identifier) if identifier in self._nodes else -1
        self._buttons["edit"].setEnabled(bool(node and node.descriptor.editable))
        self._buttons["delete"].setEnabled(bool(identifiers))
        self._buttons["undo"].setEnabled(node is not None and index <= self._cursor)

    def _dispatch(self, action: str) -> None:
        if action == "delete":
            identifiers = self.selected_identifiers()
            if identifiers:
                self._delete_callback(identifiers)
            return
        identifier = self.selected_identifier()
        if identifier is None:
            return
        callback = self._edit_callback if action == "edit" else self._undo_callback
        callback(identifier)
