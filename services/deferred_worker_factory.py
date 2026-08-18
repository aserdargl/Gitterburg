"""Deferred worker factory backed by injected worker builders."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject

from services.generation_request import GenerationRequest
from services.update_service import UpdateInfo
from services.worker_factory_protocol import WorkerFactoryProtocol


GenerationWorkerBuilder = Callable[[GenerationRequest], QObject]
UpdateCheckWorkerBuilder = Callable[[str, int], QObject]
UpdateDownloadWorkerBuilder = Callable[[UpdateInfo], QObject]


class DeferredWorkerFactory(WorkerFactoryProtocol):
    """Create workers without importing their heavy implementations at startup."""

    def __init__(
        self,
        generation_builder: GenerationWorkerBuilder,
        update_check_builder: UpdateCheckWorkerBuilder,
        update_download_builder: UpdateDownloadWorkerBuilder,
    ) -> None:
        self._generation_builder = generation_builder
        self._update_check_builder = update_check_builder
        self._update_download_builder = update_download_builder

    def create_generation_worker(self, request: GenerationRequest) -> QObject:
        """Create a generation worker on first generation demand."""
        return self._generation_builder(request)

    def create_update_check_worker(
        self,
        current_version: str,
        current_sequence: int,
    ) -> QObject:
        """Create an update-check worker without loading generation services."""
        return self._update_check_builder(current_version, current_sequence)

    def create_update_download_worker(self, update: UpdateInfo) -> QObject:
        """Create an update-download worker without loading generation services."""
        return self._update_download_builder(update)

