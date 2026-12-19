"""Interaction coverage for the Texture Studio element-tree widget."""

from PySide6.QtWidgets import QApplication

from services.texture.operation_descriptor import TextureOperationDescriptor
from services.texture.operation_node import TextureOperationNode
from ui_components.texture_operation_tree_widget import TextureOperationTreeWidget


def test_selected_operation_routes_edit_delete_and_undo_commands() -> None:
    """One selected node must be the source for every tree command."""
    _application()
    calls: list[tuple[str, str]] = []
    widget = TextureOperationTreeWidget(
        lambda identifier: calls.append(("edit", identifier)),
        lambda identifiers: calls.append(("delete", identifiers)),
        lambda identifier: calls.append(("undo", identifier)),
    )
    widget.set_operations((_node("operation-1"),), 0)
    widget._tree.setCurrentItem(widget._tree.topLevelItem(0).child(0))

    for button in widget._buttons.values():
        button.click()

    assert calls == [
        ("edit", "operation-1"),
        ("delete", ("operation-1",)),
        ("undo", "operation-1"),
    ]


def test_undone_operation_cannot_be_undone_twice() -> None:
    """An inactive descendant must keep Edit/Delete but disable Undo."""
    _application()
    widget = TextureOperationTreeWidget(lambda _id: None, lambda _id: None, lambda _id: None)
    widget.set_operations((_node("operation-1"),), -1)
    widget._tree.setCurrentItem(widget._tree.topLevelItem(0).child(0))

    assert widget._buttons["edit"].isEnabled()
    assert widget._buttons["delete"].isEnabled()
    assert not widget._buttons["undo"].isEnabled()


def test_multiple_selected_operations_are_deleted_together() -> None:
    """Extended selection must route every selected node to one delete command."""
    _application()
    deleted: list[tuple[str, ...]] = []
    widget = TextureOperationTreeWidget(lambda _id: None, deleted.append, lambda _id: None)
    widget.set_operations((_node("operation-1"), _node("operation-2")), 1)
    root = widget._tree.topLevelItem(0)
    root.child(0).setSelected(True)
    root.child(1).setSelected(True)

    widget._buttons["delete"].click()

    assert deleted == [("operation-1", "operation-2")]
    assert not widget._buttons["edit"].isEnabled()
    assert not widget._buttons["undo"].isEnabled()


def _node(identifier: str) -> TextureOperationNode:
    descriptor = TextureOperationDescriptor("texture", "Relief · Bricks", "relief")
    return TextureOperationNode(identifier, descriptor)


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_context_menu_targets_clicked_operation_and_keeps_multiple_selection():
    _application()
    edited, deleted = [], []
    widget = TextureOperationTreeWidget(edited.append, deleted.append, lambda _: None)
    widget.set_operations((_node("a"), _node("b")), 1)
    widget.show()
    tree = widget._tree
    root = tree.topLevelItem(0)
    tree.setCurrentItem(root.child(0))
    tree.customContextMenuRequested.emit(tree.visualItemRect(root).center())
    assert not widget._tree_menu.isVisible()
    pos = tree.visualItemRect(root.child(1)).center()
    tree.customContextMenuRequested.emit(pos)
    assert widget._tree_menu.isVisible()
    widget._edit_action.trigger()
    widget._tree_menu.close()
    assert edited == ["b"]
    root.child(0).setSelected(True)
    tree.customContextMenuRequested.emit(pos)
    assert not widget._edit_action.isEnabled()
    widget._delete_action.trigger()
    assert deleted == [("a", "b")]
    widget.close()
