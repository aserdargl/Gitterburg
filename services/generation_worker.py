from __future__ import annotations
from services.result import Result
from PySide6.QtCore import QObject, Signal

from services.generation_request import GenerationRequest
from services.model_generator_protocol import ModelGeneratorProtocol
from services.performance_constants import DEFAULT_PERFORMANCE_PROFILE
from services.runtime_configurator_protocol import RuntimeConfiguratorProtocol
from services.worker_messages import GENERATION_CANCELLED_MESSAGE
from services.generation_display_timing import display_step, use_display_timing


class ModelGenerationWorker(QObject):
    finished = Signal(int, str, bool, str, object)
    failed = Signal(int, str, bool, str)

    def __init__(
        self,
        request: GenerationRequest,
        model_generator: ModelGeneratorProtocol,
        runtime_configurator: RuntimeConfiguratorProtocol,
    ):
        super().__init__()
        self.request = request
        self.model_generator = model_generator
        self.runtime_configurator = runtime_configurator
        self.cancel_requested = False

    def cancel(self) -> None:
        """Request cancellation of the active generation."""
        self.cancel_requested = True

    def run(self) -> None:
        """Run model generation and emit success or failure."""
        with use_display_timing(self.request.display_timing):
            self.request.display_timing.mark("worker_started_seconds")
            self._run_generation()

    def _run_generation(self) -> None:
        self._configure_runtime()
        if self._stop_if_cancelled():
            return
        result = self._generate_model()
        if self._stop_if_cancelled():
            return
        if result.is_success:
            self._emit_finished(result.value)
            return
        if str(result.error) == GENERATION_CANCELLED_MESSAGE:
            self._emit_cancelled()
            return
        self._emit_failure(str(result.error))

    @display_step("runtime_configuration_seconds")
    def _configure_runtime(self) -> None:
        profile = self.request.performance_profile or DEFAULT_PERFORMANCE_PROFILE
        self.runtime_configurator.configure(profile)

    def _stop_if_cancelled(self) -> bool:
        if not self.cancel_requested:
            return False
        self._emit_cancelled()
        return True

    @display_step("worker_generation_seconds")
    def _generate_model(self) -> Result[object]:
        return self.model_generator.generate(
            self.request.mode,
            self.request.values,
            self.request.mesh_override,
            self.request.point_budget,
            lambda: self.cancel_requested,
            bool(self.request.preview),
            None,
        )

    def _emit_finished(self, model: object) -> None:
        self.request.display_timing.mark("worker_finished_seconds")
        self.finished.emit(
            self.request.generation_id,
            self.request.mode,
            self.request.preview,
            self.request.cache_key,
            model,
        )

    def _emit_cancelled(self) -> None:
        self.failed.emit(
            self.request.generation_id,
            self.request.mode,
            self.request.preview,
            GENERATION_CANCELLED_MESSAGE,
        )

    def _emit_failure(self, error: str | None) -> None:
        stage = self.model_generator.current_stage()
        message = f"Stage: {stage}\n{error}" if error else f"Stage: {stage}\nNo explicit error was returned."
        self.failed.emit(
            self.request.generation_id,
            self.request.mode,
            self.request.preview,
            message,
        )
