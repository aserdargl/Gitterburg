"""Structured, persistent timing diagnostics for model generation."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from time import perf_counter
from typing import Any
from uuid import uuid4

from core.acceleration_settings import current_acceleration_settings
from services.mesh_diagnostic_log import diagnostic_json_default
from services.generation_performance_constants import (
    GENERATION_ERROR_MAX_LENGTH,
    GENERATION_EVENT_COMPLETED,
    GENERATION_EVENT_PHASE_COMPLETED,
    GENERATION_EVENT_STARTED,
    GENERATION_ITERATION_PHASE_NAME,
    GENERATION_ITERATION_STAGE_MARKER,
    GENERATION_OUTCOME_FAILURE,
    GENERATION_OUTCOME_SUCCESS,
    GENERATION_PERFORMANCE_LOG_BACKUP_COUNT,
    GENERATION_PERFORMANCE_LOG_MAX_BYTES,
    GENERATION_PERFORMANCE_LOG_PATH,
    GENERATION_PERFORMANCE_LOGGER_NAME,
)


@dataclass
class GenerationPerformanceSession:
    """Tracks elapsed time for one model-generation request."""

    mode: str
    preview: bool
    mesh_override: int | None
    point_budget: int | None
    session_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: float = field(default_factory=perf_counter)
    phase_started_at: float = field(default_factory=perf_counter)
    stage: str = ""
    request_values: dict[str, Any] = field(default_factory=dict)

    def start(self) -> None:
        """Write the generation-start event."""
        _write_event(GENERATION_EVENT_STARTED, self, self._request_payload())

    def move_to_stage(self, stage: str) -> None:
        """Complete the previous phase and start the supplied phase."""
        stage_text = str(stage).strip()
        if not stage_text or stage_text == self.stage:
            return
        self._complete_phase()
        self.stage = stage_text
        self.phase_started_at = perf_counter()

    def finish(self, result: Any) -> None:
        """Write the final outcome and model summary."""
        self._complete_phase()
        payload = self._result_payload(result)
        payload["elapsed_seconds"] = _elapsed(self.started_at)
        _write_event(GENERATION_EVENT_COMPLETED, self, payload)

    def _complete_phase(self) -> None:
        if not self.stage:
            return
        payload = {"phase": self.stage, "elapsed_seconds": _elapsed(self.phase_started_at)}
        _write_event(GENERATION_EVENT_PHASE_COMPLETED, self, payload)

    def _request_payload(self) -> dict[str, Any]:
        return {
            "mesh_override": self.mesh_override,
            "point_budget": self.point_budget,
            "values": self.request_values,
        }

    def _result_payload(self, result: Any) -> dict[str, Any]:
        if not bool(getattr(result, "is_success", False)):
            return _failure_payload(getattr(result, "error", None))
        return _success_payload(getattr(result, "value", None))


_ACTIVE_SESSION: ContextVar[GenerationPerformanceSession | None] = ContextVar(
    "generation_performance_session", default=None,
)


def begin_generation_performance(
    mode: str,
    preview: bool,
    mesh_override: int | None,
    point_budget: int | None,
    values: dict[str, Any] | None = None,
) -> GenerationPerformanceSession:
    """Start a structured timing session for one generation request."""
    session = GenerationPerformanceSession(mode, preview, mesh_override, point_budget)
    session.request_values = dict(values or {})
    _ACTIVE_SESSION.set(session)
    session.start()
    return session


def record_generation_stage(stage: str) -> None:
    """Record a stage transition for the active generation timing session."""
    session = _ACTIVE_SESSION.get()
    if session is not None:
        session.move_to_stage(_performance_stage(stage))


def finish_generation_performance(session: GenerationPerformanceSession, result: Any) -> None:
    """Finish the supplied timing session and clear its active context."""
    session.finish(result)
    if _ACTIVE_SESSION.get() is session:
        _ACTIVE_SESSION.set(None)


def _success_payload(model: Any) -> dict[str, Any]:
    return {
        "outcome": GENERATION_OUTCOME_SUCCESS,
        "vertices": _collection_length(model, "vertices"),
        "faces": _collection_length(model, "faces"),
        "profile": _scalar_profile(model),
    }


def _failure_payload(error: Any) -> dict[str, Any]:
    return {
        "outcome": GENERATION_OUTCOME_FAILURE,
        "error": str(error or "")[:GENERATION_ERROR_MAX_LENGTH],
    }


def _scalar_profile(model: Any) -> dict[str, Any]:
    profile = getattr(model, "profile", {}) or {}
    return {
        str(key): value
        for key, value in profile.items()
        if isinstance(value, (bool, int, float, str))
    }


def _collection_length(model: Any, attribute: str) -> int:
    values = getattr(model, attribute, ())
    return len(values) if values is not None else 0


def _elapsed(started_at: float) -> float:
    return round(max(perf_counter() - started_at, 0.0), 6)


def _performance_stage(stage: str) -> str:
    stage_text = str(stage)
    if GENERATION_ITERATION_STAGE_MARKER not in stage_text:
        return stage_text
    prefix = stage_text.split(GENERATION_ITERATION_STAGE_MARKER, 1)[0]
    return f"{prefix}{GENERATION_ITERATION_PHASE_NAME}"


def _write_event(
    event: str,
    session: GenerationPerformanceSession,
    details: dict[str, Any],
) -> None:
    payload = _base_payload(event, session)
    payload.update(details)
    logger = _performance_logger()
    if logger is not None:
        logger.info(json.dumps(payload, ensure_ascii=True, sort_keys=True, default=diagnostic_json_default))


def _base_payload(event: str, session: GenerationPerformanceSession) -> dict[str, Any]:
    from services.generation_display_timing import current_display_timing

    display = current_display_timing()
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "session_id": session.session_id,
        "display_session_id": display.session_id if display is not None else None,
        "mode": session.mode,
        "preview": session.preview,
        "rust_acceleration_enabled": (
            current_acceleration_settings().rust_enabled
        ),
    }


def _performance_logger() -> logging.Logger | None:
    logger = logging.getLogger(GENERATION_PERFORMANCE_LOGGER_NAME)
    if logger.handlers:
        return logger
    return _configure_logger(logger)


def record_display_performance(payload: dict[str, Any]) -> None:
    """Write an end-to-end request record beside the existing worker timings."""
    logger = _performance_logger()
    if logger is not None:
        details = dict(payload, event="generation_display_completed",
                       timestamp=datetime.now(timezone.utc).isoformat())
        logger.info(json.dumps(details, sort_keys=True, default=diagnostic_json_default))


def _configure_logger(logger: logging.Logger) -> logging.Logger | None:
    try:
        GENERATION_PERFORMANCE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = _rotating_handler()
    except OSError:
        return None
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def _rotating_handler() -> RotatingFileHandler:
    handler = RotatingFileHandler(
        GENERATION_PERFORMANCE_LOG_PATH,
        maxBytes=GENERATION_PERFORMANCE_LOG_MAX_BYTES,
        backupCount=GENERATION_PERFORMANCE_LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler
