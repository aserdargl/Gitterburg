from __future__ import annotations

from PySide6.QtCore import QObject

from services.generation_worker import ModelGenerationWorker
from services.generation_request import GenerationRequest
from services.installer_downloader_protocol import InstallerDownloaderProtocol
from services.model_generator_protocol import ModelGeneratorProtocol
from services.runtime_configurator_protocol import RuntimeConfiguratorProtocol
from services.update_check_worker import UpdateCheckWorker
from services.update_checker_protocol import UpdateCheckerProtocol
from services.update_download_worker import UpdateDownloadWorker
from services.update_service import UpdateInfo
from services.worker_factory_protocol import WorkerFactoryProtocol


class DefaultWorkerFactory(WorkerFactoryProtocol):
    """Builds the concrete background workers used by Gitterburg."""

    def __init__(
        self,
        model_generator: ModelGeneratorProtocol,
        runtime_configurator: RuntimeConfiguratorProtocol,
        update_checker: UpdateCheckerProtocol,
        installer_downloader: InstallerDownloaderProtocol,
    ):
        self.model_generator = model_generator
        self.runtime_configurator = runtime_configurator
        self.update_checker = update_checker
        self.installer_downloader = installer_downloader

    def create_generation_worker(self, request: GenerationRequest) -> QObject:
        """Create the default model generation worker."""
        return ModelGenerationWorker(request, self.model_generator, self.runtime_configurator)

    def create_update_check_worker(self, current_version: str, current_sequence: int) -> QObject:
        """Create the default release update checker."""
        return UpdateCheckWorker(current_version, current_sequence, self.update_checker)

    def create_update_download_worker(self, update: UpdateInfo) -> QObject:
        """Create the default release installer downloader."""
        return UpdateDownloadWorker(update, self.installer_downloader)
