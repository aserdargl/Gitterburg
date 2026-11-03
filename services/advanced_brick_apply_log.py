"""Persistent diagnostics for the advanced brick STL apply workflow."""

from __future__ import annotations

import logging
from services.app_data_paths import diagnostic_log_dir


ADVANCED_BRICK_APPLY_LOG_PATH = diagnostic_log_dir() / "advanced_brick_apply.log"
_LOGGER_NAME = "gitterburg.advanced_brick_apply"


def log_advanced_brick_apply(message: str, *args) -> None:
    """Append one timestamped apply diagnostic to the dedicated local log file."""
    logger = logging.getLogger(_LOGGER_NAME)
    _ensure_log_handler(logger)
    logger.info(message, *args)


def _ensure_log_handler(logger: logging.Logger) -> None:
    if logger.handlers:
        return
    ADVANCED_BRICK_APPLY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(ADVANCED_BRICK_APPLY_LOG_PATH, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
