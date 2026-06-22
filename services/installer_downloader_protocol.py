from __future__ import annotations

from pathlib import Path
from typing import Protocol

from services.update_info import UpdateInfo
from services.result import Result


class InstallerDownloaderProtocol(Protocol):
    """Downloads update installers."""

    def download(self, update: UpdateInfo) -> Result[Path]:
        """Download an installer and return a result envelope."""
        ...
