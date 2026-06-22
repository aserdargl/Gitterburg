from __future__ import annotations

from pathlib import Path

from services.update_info import UpdateInfo
from services.update_service import download_installer
from services.result import Result


class InstallerDownloader:
    """Downloads installers from update metadata."""

    def download(self, update: UpdateInfo) -> Result[Path]:
        """Download an installer and return its local path."""
        return download_installer(update)
