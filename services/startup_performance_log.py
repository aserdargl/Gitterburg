"""Structured, persistent diagnostics for application startup."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from branding import active_brand
from services.app_data_paths import diagnostic_log_dir
from services.app_data_path_constants import DIAGNOSTIC_LOG_DIRECTORY_ENV_VAR
from services.startup_performance_constants import (
    DEVELOPMENT_LOG_PATH,
    STARTUP_EVENT_COMPLETED,
    STARTUP_EVENT_STARTED,
    STARTUP_EVENT_STEP_COMPLETED,
    STARTUP_LOG_BACKUP_COUNT,
    STARTUP_LOG_DIRECTORY_NAME,
    STARTUP_LOG_FILENAME,
    STARTUP_LOG_MAX_BYTES,
    STARTUP_LOGGER_NAME,
    STARTUP_OUTCOME_FAILURE,
    STARTUP_OUTCOME_SUCCESS,
)


@dataclass
class StartupPerformanceSession:
    """Track elapsed phases for one application launch."""

    session_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: float = field(default_factory=perf_counter)
    step_started_at: float = field(default_factory=perf_counter)

    def start(self) -> None:
        """Write the initial startup event."""
        _write_event(STARTUP_EVENT_STARTED, self, {})

    def record_step(self, step: str) -> None:
        """Record one completed startup phase."""
        details = {"step": step, "elapsed_seconds": _elapsed(self.step_started_at)}
        details["total_seconds"] = _elapsed(self.started_at)
        _write_event(STARTUP_EVENT_STEP_COMPLETED, self, details)
        self.step_started_at = perf_counter()

    def finish(self, step: str, error: BaseException | None = None) -> None:
        """Write the final startup outcome."""
        details = _completion_details(self, step, error)
        _write_event(STARTUP_EVENT_COMPLETED, self, details)


_ACTIVE_SESSION: StartupPerformanceSession | None = None


def begin_startup_performance() -> StartupPerformanceSession:
    """Start startup timing once and return the active session."""
    global _ACTIVE_SESSION
    if _ACTIVE_SESSION is None:
        _ACTIVE_SESSION = StartupPerformanceSession()
        _ACTIVE_SESSION.start()
    return _ACTIVE_SESSION


def record_startup_step(step: str) -> None:
    """Record a phase for the active startup session."""
    begin_startup_performance().record_step(step)


def finish_startup_performance(
    step: str,
    error: BaseException | None = None,
) -> None:
    """Finish and clear the active startup session."""
    global _ACTIVE_SESSION
    session = begin_startup_performance()
    session.finish(step, error)
    _ACTIVE_SESSION = None


def _completion_details(
    session: StartupPerformanceSession,
    step: str,
    error: BaseException | None,
) -> dict[str, object]:
    details: dict[str, object] = {
        "step": step,
        "outcome": STARTUP_OUTCOME_FAILURE if error else STARTUP_OUTCOME_SUCCESS,
        "elapsed_seconds": _elapsed(session.started_at),
    }
    if error is not None:
        details["error"] = f"{type(error).__name__}: {error}"
    return details


def _write_event(
    event: str,
    session: StartupPerformanceSession,
    details: dict[str, object],
) -> None:
    payload = _base_payload(event, session)
    payload.update(details)
    logger = _performance_logger()
    if logger is not None:
        logger.info(json.dumps(payload, ensure_ascii=True, sort_keys=True))


def _base_payload(
    event: str,
    session: StartupPerformanceSession,
) -> dict[str, object]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "session_id": session.session_id,
        "frozen": bool(getattr(sys, "frozen", False)),
    }


def _elapsed(started_at: float) -> float:
    return round(max(perf_counter() - started_at, 0.0), 6)


def _performance_logger() -> logging.Logger | None:
    logger = logging.getLogger(STARTUP_LOGGER_NAME)
    if logger.handlers:
        return logger
    return _configure_logger(logger)


def _configure_logger(logger: logging.Logger) -> logging.Logger | None:
    try:
        path = _startup_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _rotating_handler(path)
    except OSError:
        return None
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def _startup_log_path() -> Path:
    if os.environ.get(DIAGNOSTIC_LOG_DIRECTORY_ENV_VAR):
        return diagnostic_log_dir() / STARTUP_LOG_FILENAME
    if not getattr(sys, "frozen", False):
        return DEVELOPMENT_LOG_PATH
    local_data = Path(os.environ.get("LOCALAPPDATA", str(Path.cwd())))
    return (
        local_data
        / active_brand().app_data_folder
        / STARTUP_LOG_DIRECTORY_NAME
        / STARTUP_LOG_FILENAME
    )


def _rotating_handler(path: Path) -> RotatingFileHandler:
    handler = RotatingFileHandler(
        path,
        maxBytes=STARTUP_LOG_MAX_BYTES,
        backupCount=STARTUP_LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler
