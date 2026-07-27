"""Structured, persistent timing diagnostics for UI actions."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from time import perf_counter
from uuid import uuid4

from services.ui_performance_constants import (
    UI_EVENT_ACTION_COMPLETED,
    UI_EVENT_ACTION_STARTED,
    UI_EVENT_STEP_COMPLETED,
    UI_OUTCOME_FAILURE,
    UI_OUTCOME_SUCCESS,
    UI_PERFORMANCE_LOG_BACKUP_COUNT,
    UI_PERFORMANCE_LOG_MAX_BYTES,
    UI_PERFORMANCE_LOG_PATH,
    UI_PERFORMANCE_LOGGER_NAME,
)


@dataclass
class UiPerformanceSession:
    """Track elapsed time for one synchronous UI action."""

    action: str
    target: str
    session_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: float = field(default_factory=perf_counter)
    step_started_at: float = field(default_factory=perf_counter)

    def start(self) -> None:
        """Write the UI action start event."""
        _write_event(UI_EVENT_ACTION_STARTED, self, {})

    def record_step(self, step: str) -> None:
        """Write one completed UI step and reset the step timer."""
        details = {"step": step, "elapsed_seconds": _elapsed(self.step_started_at)}
        details["total_seconds"] = _elapsed(self.started_at)
        _write_event(UI_EVENT_STEP_COMPLETED, self, details)
        self.step_started_at = perf_counter()

    def finish(self, error: BaseException | None = None) -> None:
        """Write the final UI action outcome."""
        details = {"outcome": UI_OUTCOME_FAILURE if error else UI_OUTCOME_SUCCESS}
        details["elapsed_seconds"] = _elapsed(self.started_at)
        if error is not None:
            details["error"] = f"{type(error).__name__}: {error}"
        _write_event(UI_EVENT_ACTION_COMPLETED, self, details)


_ACTIVE_SESSION: ContextVar[UiPerformanceSession | None] = ContextVar(
    "ui_performance_session",
    default=None,
)


def begin_ui_performance(action: str, target: str) -> UiPerformanceSession:
    """Start and activate one UI performance session."""
    session = UiPerformanceSession(action, target)
    _ACTIVE_SESSION.set(session)
    session.start()
    return session


def record_ui_performance_step(step: str) -> None:
    """Record a completed step for the active UI session."""
    session = _ACTIVE_SESSION.get()
    if session is not None:
        session.record_step(step)


def finish_ui_performance(
    session: UiPerformanceSession,
    error: BaseException | None = None,
) -> None:
    """Finish the supplied UI session and clear active state."""
    session.finish(error)
    if _ACTIVE_SESSION.get() is session:
        _ACTIVE_SESSION.set(None)


def _write_event(
    event: str,
    session: UiPerformanceSession,
    details: dict[str, object],
) -> None:
    payload = _base_payload(event, session)
    payload.update(details)
    logger = _performance_logger()
    if logger is not None:
        logger.info(json.dumps(payload, ensure_ascii=True, sort_keys=True))


def _base_payload(event: str, session: UiPerformanceSession) -> dict[str, object]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "session_id": session.session_id,
        "action": session.action,
        "target": session.target,
    }


def _elapsed(started_at: float) -> float:
    return round(max(perf_counter() - started_at, 0.0), 6)


def _performance_logger() -> logging.Logger | None:
    logger = logging.getLogger(UI_PERFORMANCE_LOGGER_NAME)
    if logger.handlers:
        return logger
    return _configure_logger(logger)


def _configure_logger(logger: logging.Logger) -> logging.Logger | None:
    try:
        UI_PERFORMANCE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = _rotating_handler()
    except OSError:
        return None
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def _rotating_handler() -> RotatingFileHandler:
    handler = RotatingFileHandler(
        UI_PERFORMANCE_LOG_PATH,
        maxBytes=UI_PERFORMANCE_LOG_MAX_BYTES,
        backupCount=UI_PERFORMANCE_LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler

