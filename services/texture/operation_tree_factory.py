"""Composition helper for the Texture Studio element tree."""

from uuid import uuid4

from .history_constants import TEXTURE_HISTORY_MAX_STATES
from .operation_tree import TextureOperationTree


def build_texture_operation_tree() -> TextureOperationTree:
    """Build one bounded operation tree for the active desktop session."""
    return TextureOperationTree(lambda: uuid4().hex, TEXTURE_HISTORY_MAX_STATES)

