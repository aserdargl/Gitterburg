from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal as Signal, pyqtSlot as Slot

from services.update_checker_protocol import UpdateCheckerProtocol


class UpdateCheckWorker(QObject):
    """Checks whether a new application release is available."""

    finished = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        current_version: str,
        current_sequence: int,
        update_checker: UpdateCheckerProtocol,
    ):
        super().__init__()
        self.current_version = current_version
        self.current_sequence = current_sequence
        self.update_checker = update_checker

    @Slot()
    def run(self) -> None:
        """Run the update check and emit the result."""
        result = self.update_checker.get_latest_update(self.current_version, self.current_sequence)
        if result.is_success:
            self.finished.emit(result.value)
            return
        self.failed.emit(result.error or "Update check failed.")
