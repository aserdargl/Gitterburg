"""Metadata describing one editable Texture Studio operation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TextureOperationDescriptor:
    """Describe how one committed Texture operation was produced."""

    kind: str
    title: str
    operation: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    editable: bool = True

