from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal as Signal, pyqtSlot as Slot

from services.installer_downloader_protocol import InstallerDownloaderProtocol
from services.update_service import UpdateInfo


class UpdateDownloadWorker(QObject):
    """Downloads a selected release installer."""

    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, update: UpdateInfo, installer_downloader: InstallerDownloaderProtocol):
        super().__init__()
        self.update = update
        self.installer_downloader = installer_downloader

    @Slot()
    def run(self) -> None:
        """Run the installer download and emit the local path."""
        result = self.installer_downloader.download(self.update)
        if result.is_success:
            self.finished.emit(str(result.value))
            return
        self.failed.emit(result.error or "Installer download failed.")
