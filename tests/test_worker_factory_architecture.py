from __future__ import annotations

from pathlib import Path

from services.default_worker_factory import DefaultWorkerFactory
from services.generation_request import GenerationRequest
from services.update_info import UpdateInfo


ROOT = Path(__file__).resolve().parents[1]


def test_worker_factory_uses_injected_dependencies() -> None:
    """Every worker must receive the dependency supplied to the factory."""
    dependencies = [object() for _ in range(4)]
    factory = DefaultWorkerFactory(*dependencies)

    generation_worker = factory.create_generation_worker(_generation_request())
    check_worker = factory.create_update_check_worker("1.0.0", 1)
    download_worker = factory.create_update_download_worker(_update_info())

    assert generation_worker.model_generator is dependencies[0]
    assert generation_worker.runtime_configurator is dependencies[1]
    assert check_worker.update_checker is dependencies[2]
    assert download_worker.installer_downloader is dependencies[3]


def test_worker_factory_has_no_concrete_composition_dependencies() -> None:
    import ast
    tree = ast.parse(_source("services/default_worker_factory.py"))
    references = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    references.update(alias.name for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names)
    assert not {"build_default_worker_factory", "ModelGeneratorService", "RuntimeConfiguratorService", "GithubUpdateChecker", "InstallerDownloader"}.intersection(references)


def test_default_worker_composition_has_single_owner() -> None:
    import ast
    references = [path for path in _production_sources() if any(isinstance(node, ast.FunctionDef) and node.name == "build_default_worker_factory" for node in ast.parse(path.read_text(encoding="utf-8")).body)]
    assert references == [ROOT / "services/worker_composition.py"]


def _generation_request() -> GenerationRequest:
    return GenerationRequest(1, "Gyroid", {}, False, None, None, "Balanced", "key")


def _update_info() -> UpdateInfo:
    return UpdateInfo("1.0.1", "v1.0.1", "", "https://example.test/app.exe", "app.exe")


def _production_sources() -> list[Path]:
    sources = list(ROOT.glob("*.py"))
    for directory in ("core", "services", "ui_components", "tools"):
        sources.extend((ROOT / directory).rglob("*.py"))
    return sources


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")
