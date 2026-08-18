"""Node entity used by the Texture Studio element tree."""

from __future__ import annotations

from dataclasses import dataclass

from .operation_descriptor import TextureOperationDescriptor


@dataclass(frozen=True)
class TextureOperationNode:
    """Identify one committed operation and its editable metadata."""

    identifier: str
    descriptor: TextureOperationDescriptor

