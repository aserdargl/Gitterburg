from __future__ import annotations

from typing import Protocol

from PySide6.QtCore import QObject

from services.generation_request import GenerationRequest
from services.update_service import UpdateInfo


class WorkerFactoryProtocol(Protocol):
    """Creates background workers used by the main window."""

    def create_generation_worker(self, request: GenerationRequest) -> QObject:
        """Create a model generation worker for the supplied request."""
        ...

    def create_update_check_worker(self, current_version: str, current_sequence: int) -> QObject:
        """Create an update check worker for the supplied app release identity."""
        ...

    def create_update_download_worker(self, update: UpdateInfo) -> QObject:
        """Create an update download worker for the supplied release."""
        ...
