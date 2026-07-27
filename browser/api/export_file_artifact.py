from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExportFileArtifact:
    """File-backed HTTP export that can be streamed and removed after sending."""

    path: Path
    content_type: str
    filename: str
    remove_after_send: bool = True

