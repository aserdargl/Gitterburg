"""Session model for the Texture Studio element tree."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .operation_descriptor import TextureOperationDescriptor
from .operation_node import TextureOperationNode


class TextureOperationTree:
    """Track committed Texture operations and the active history cursor."""

    def __init__(self, identifier_factory: Callable[[], str], max_nodes: int) -> None:
        self._identifier_factory = identifier_factory
        self._max_nodes = max_nodes
        self._nodes: list[TextureOperationNode] = []
        self._cursor = -1

    @property
    def nodes(self) -> tuple[TextureOperationNode, ...]:
        """Return every retained operation in display order."""
        return tuple(self._nodes)

    @property
    def cursor(self) -> int:
        """Return the index of the latest active operation."""
        return self._cursor

    def record(self, descriptor: TextureOperationDescriptor) -> TextureOperationNode:
        """Append an operation and discard the inactive descendant branch."""
        self._nodes = self._nodes[:self._cursor + 1]
        node = TextureOperationNode(self._identifier_factory(), descriptor)
        self._nodes.append(node)
        self._cursor = len(self._nodes) - 1
        self._prune()
        return node

    def undo(self) -> None:
        """Move the active cursor to the preceding operation."""
        if self._cursor >= 0:
            self._cursor -= 1

    def redo(self) -> None:
        """Move the active cursor to the next retained operation."""
        if self._cursor + 1 < len(self._nodes):
            self._cursor += 1

    def node(self, identifier: str) -> TextureOperationNode | None:
        """Return one operation by its stable tree identifier."""
        return next((node for node in self._nodes if node.identifier == identifier), None)

    def nodes_for(self, identifiers: Iterable[str]) -> tuple[TextureOperationNode, ...]:
        """Return existing selected operations in dependency order."""
        selected = set(identifiers)
        return tuple(node for node in self._nodes if node.identifier in selected)

    def steps_before(self, identifier: str) -> int:
        """Return undo steps required to reach the state before one node."""
        index = self._index(identifier)
        if index is None or index > self._cursor:
            return 0
        return self._cursor - index + 1

    def moves_before(self, identifier: str) -> tuple[int, int]:
        """Return undo and redo counts needed to reach a node's parent state."""
        index = self._index(identifier)
        if index is None:
            return 0, 0
        target = index - 1
        return max(self._cursor - target, 0), max(target - self._cursor, 0)

    def discard_from(self, identifier: str) -> None:
        """Delete one operation and every dependent descendant."""
        index = self._index(identifier)
        if index is None:
            return
        self._nodes = self._nodes[:index]
        self._cursor = min(self._cursor, index - 1)

    def reset(self) -> None:
        """Remove every operation belonging to the replaced source mesh."""
        self._nodes.clear()
        self._cursor = -1

    def _index(self, identifier: str) -> int | None:
        return next((index for index, node in enumerate(self._nodes) if node.identifier == identifier), None)

    def _prune(self) -> None:
        overflow = max(len(self._nodes) - self._max_nodes, 0)
        if overflow == 0:
            return
        del self._nodes[:overflow]
        self._cursor -= overflow
