from __future__ import annotations

from services.default_worker_factory import DefaultWorkerFactory
from services.generation_progress import DEFAULT_GENERATION_PROGRESS
from services.github_update_checker import GithubUpdateChecker
from services.installer_downloader import InstallerDownloader
from services.model_generator_service import ModelGeneratorService
from services.runtime_configurator_service import RuntimeConfiguratorService
from services.worker_factory_protocol import WorkerFactoryProtocol


def build_default_worker_factory() -> WorkerFactoryProtocol:
    """Build the production worker dependency graph."""
    return DefaultWorkerFactory(
        model_generator=ModelGeneratorService(
            progress_reader=DEFAULT_GENERATION_PROGRESS,
        ),
        runtime_configurator=RuntimeConfiguratorService(),
        update_checker=GithubUpdateChecker(),
        installer_downloader=InstallerDownloader(),
    )
