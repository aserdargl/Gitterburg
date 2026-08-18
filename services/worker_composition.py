from __future__ import annotations

from services.deferred_worker_factory import DeferredWorkerFactory
from services.generation_request import GenerationRequest
from services.update_service import UpdateInfo
from services.worker_factory_protocol import WorkerFactoryProtocol


def build_default_worker_factory() -> WorkerFactoryProtocol:
    """Build the deferred production worker dependency graph."""
    return DeferredWorkerFactory(
        _build_generation_worker,
        _build_update_check_worker,
        _build_update_download_worker,
    )


def _build_generation_worker(request: GenerationRequest):
    from services.generation_progress import DEFAULT_GENERATION_PROGRESS
    from services.generation_worker import ModelGenerationWorker
    from services.model_generator_service import ModelGeneratorService
    from services.runtime_configurator_service import RuntimeConfiguratorService

    generator = ModelGeneratorService(progress_reader=DEFAULT_GENERATION_PROGRESS)
    return ModelGenerationWorker(request, generator, RuntimeConfiguratorService())


def _build_update_check_worker(current_version: str, current_sequence: int):
    from services.github_update_checker import GithubUpdateChecker
    from services.update_check_worker import UpdateCheckWorker

    return UpdateCheckWorker(current_version, current_sequence, GithubUpdateChecker())


def _build_update_download_worker(update: UpdateInfo):
    from services.installer_downloader import InstallerDownloader
    from services.update_download_worker import UpdateDownloadWorker

    return UpdateDownloadWorker(update, InstallerDownloader())
