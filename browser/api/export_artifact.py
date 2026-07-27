from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExportArtifact:
    """Binary file returned by one browser export use case."""

    content: bytes
    content_type: str
    filename: str

