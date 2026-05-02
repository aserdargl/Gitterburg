from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, Signal

from services.model_service import GenerationCancelledError, generate_model
from services.performance_runtime import configure_runtime


class ModelGenerationWorker(QObject):
    finished = Signal(int, str, bool, str, object)
    failed = Signal(int, str, bool, str)

    def __init__(self, request: dict):
        super().__init__()
        self.request = request
        self.cancel_requested = False

    def cancel(self) -> None:
        self.cancel_requested = True

    def run(self) -> None:
        try:
            configure_runtime(self.request.get("performance_profile", "Normal"))
            if self.cancel_requested:
                self.failed.emit(
                    self.request["generation_id"],
                    self.request["mode"],
                    self.request["preview"],
                    "Generation cancelled.",
                )
                return
            model = generate_model(
                self.request["mode"],
                self.request["values"],
                mesh_pts_override=self.request["mesh_override"],
                point_budget=self.request.get("point_budget"),
                cancel_check=lambda: self.cancel_requested,
            )
            if self.cancel_requested:
                self.failed.emit(
                    self.request["generation_id"],
                    self.request["mode"],
                    self.request["preview"],
                    "Generation cancelled.",
                )
                return
            self.finished.emit(
                self.request["generation_id"],
                self.request["mode"],
                self.request["preview"],
                self.request["cache_key"],
                model,
            )
        except GenerationCancelledError:
            self.failed.emit(
                self.request["generation_id"],
                self.request["mode"],
                self.request["preview"],
                "Generation cancelled.",
            )
        except Exception as exc:
            self.failed.emit(
                self.request["generation_id"],
                self.request["mode"],
                self.request["preview"],
                f"{exc}\n{traceback.format_exc()}",
            )
