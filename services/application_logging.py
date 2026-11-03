"""Persistent diagnostics for ordinary module loggers."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from branding import active_brand
from services.app_data_paths import app_data_dir
from services.app_data_path_constants import DIAGNOSTIC_LOG_DIRECTORY_ENV_VAR

LOG_FILENAME = "application.log"
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3
# Only first-party packages log at DEBUG; third-party libraries stay at WARNING.
APPLICATION_LOGGER_NAMES = ("core", "services", "ui_components", "cad_workspace", "browser")


class _DiagnosticFileHandler(RotatingFileHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        # Disk/rotation failures must not write to a frozen application's stderr.
        return


def application_log_path() -> Path:
    """Honor test/runtime redirection, otherwise use writable app-data logs."""
    configured = os.environ.get(DIAGNOSTIC_LOG_DIRECTORY_ENV_VAR)
    local_data = os.environ.get("LOCALAPPDATA")
    app_directory = Path(local_data) / active_brand().app_data_folder if local_data else app_data_dir()
    directory = Path(configured).expanduser() if configured else app_directory / "logs"
    return directory / LOG_FILENAME


def configure_application_logging() -> None:
    """Attach one rotating root sink without adding a console handler."""
    root = logging.getLogger()
    if any(isinstance(handler, _DiagnosticFileHandler) for handler in root.handlers):
        return
    try:
        path = application_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _DiagnosticFileHandler(
            path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8",
        )
    except OSError:
        # Retain startup when storage is unavailable and prevent lastResort stderr.
        root.addHandler(logging.NullHandler())
        return
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(process)d %(threadName)s %(message)s",
    ))
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    for name in APPLICATION_LOGGER_NAMES:
        logging.getLogger(name).setLevel(logging.DEBUG)
