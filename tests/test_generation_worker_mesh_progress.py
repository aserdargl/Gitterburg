from __future__ import annotations

from services.generation_request import GenerationRequest
from services.generation_worker import ModelGenerationWorker
from services.result import Result


class _Generator:
    reporter = object()

    def generate(self, *_args, **_kwargs):
        self.reporter = _args[-1]
        return Result.ok(object())

    def current_stage(self) -> str:
        return "stream mesh brick 1/1"


class _RuntimeConfigurator:
    def configure(self, _profile: str) -> None:
        return None


def test_worker_keeps_chunk_progress_disabled_when_mode_is_off() -> None:
    """Automatic generation remains free of progressive UI callbacks."""
    generator = _Generator()
    worker = ModelGenerationWorker(_request(), generator, _RuntimeConfigurator())

    worker.run()

    assert generator.reporter is None
    assert hasattr(worker, "mesh_chunk_ready")


def _request() -> GenerationRequest:
    return GenerationRequest(7, "Normal", {}, False, None, None, "Balanced", "key")
