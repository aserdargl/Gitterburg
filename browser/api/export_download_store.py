from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from time import monotonic
from uuid import uuid4

from browser.api.export_file_artifact import ExportFileArtifact


DOWNLOAD_TTL_SECONDS = 3_600.0


@dataclass(frozen=True)
class _StoredDownload:
    artifact: ExportFileArtifact
    created_at: float


class ExportDownloadStore:
    """Own short-lived file downloads without exposing filesystem paths."""

    def __init__(self) -> None:
        self._items: dict[str, _StoredDownload] = {}
        self._lock = Lock()

    def add(self, artifact: ExportFileArtifact) -> str:
        """Store one generated artifact and return an opaque download token."""
        token = uuid4().hex
        with self._lock:
            self._remove_expired()
            self._items[token] = _StoredDownload(artifact, monotonic())
        return token

    def take(self, token: str) -> ExportFileArtifact | None:
        """Remove and return one artifact for single-use download."""
        with self._lock:
            self._remove_expired()
            item = self._items.pop(token, None)
        return None if item is None else item.artifact

    def _remove_expired(self) -> None:
        cutoff = monotonic() - DOWNLOAD_TTL_SECONDS
        expired = [
            token for token, item in self._items.items()
            if item.created_at < cutoff
        ]
        for token in expired:
            item = self._items.pop(token)
            item.artifact.path.unlink(missing_ok=True)

