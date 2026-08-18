"""Regression coverage for the Texture Studio element tree."""

from services.texture.operation_descriptor import TextureOperationDescriptor
from services.texture.operation_tree import TextureOperationTree


def test_record_after_undo_replaces_the_inactive_branch() -> None:
    """A new Apply after Undo must remove the obsolete descendant path."""
    tree = _tree()
    tree.record(_descriptor("Relief"))
    tree.record(_descriptor("Roughness"))
    tree.undo()

    tree.record(_descriptor("Equation"))

    assert [node.descriptor.title for node in tree.nodes] == ["Relief", "Equation"]
    assert tree.cursor == 1


def test_selected_node_reports_navigation_to_its_parent_state() -> None:
    """Tree navigation must calculate both backward and forward restoration."""
    tree = _tree()
    first = tree.record(_descriptor("Relief"))
    second = tree.record(_descriptor("Roughness"))
    tree.undo()
    tree.undo()

    assert tree.moves_before(second.identifier) == (0, 1)
    assert tree.moves_before(first.identifier) == (0, 0)


def test_deleting_a_node_removes_every_dependent_descendant() -> None:
    """Removing a parent operation must not leave invalid later geometry."""
    tree = _tree()
    first = tree.record(_descriptor("Relief"))
    tree.record(_descriptor("Roughness"))
    tree.record(_descriptor("Equation"))

    tree.discard_from(first.identifier)

    assert tree.nodes == ()
    assert tree.cursor == -1


def test_selected_nodes_are_returned_in_dependency_order() -> None:
    """Multiple selection must resolve the earliest dependency first."""
    tree = _tree()
    first = tree.record(_descriptor("Relief"))
    second = tree.record(_descriptor("Roughness"))
    third = tree.record(_descriptor("Equation"))

    selected = tree.nodes_for((third.identifier, first.identifier))

    assert selected == (first, third)
    assert second not in selected


def test_tree_prunes_operations_outside_the_shared_history_capacity() -> None:
    """The element tree must not expose operations whose snapshots are gone."""
    tree = TextureOperationTree(_identifier_factory(), 2)
    tree.record(_descriptor("First"))
    tree.record(_descriptor("Second"))
    tree.record(_descriptor("Third"))

    assert [node.descriptor.title for node in tree.nodes] == ["Second", "Third"]
    assert tree.cursor == 1


def _tree() -> TextureOperationTree:
    return TextureOperationTree(_identifier_factory(), 20)


def _descriptor(title: str) -> TextureOperationDescriptor:
    return TextureOperationDescriptor("texture", title, "relief")


def _identifier_factory():
    values = iter(("one", "two", "three", "four"))
    return lambda: next(values)
