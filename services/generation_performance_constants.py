from __future__ import annotations

from services.app_data_paths import diagnostic_log_dir


GENERATION_PERFORMANCE_LOG_PATH = (
    diagnostic_log_dir() / "generation_performance.jsonl"
)
GENERATION_PERFORMANCE_LOGGER_NAME = "gitterburg.generation_performance"
GENERATION_PERFORMANCE_LOG_MAX_BYTES = 5 * 1024 * 1024
GENERATION_PERFORMANCE_LOG_BACKUP_COUNT = 3
GENERATION_EVENT_STARTED = "generation_started"
GENERATION_EVENT_PHASE_COMPLETED = "phase_completed"
GENERATION_EVENT_COMPLETED = "generation_completed"
GENERATION_OUTCOME_SUCCESS = "success"
GENERATION_OUTCOME_FAILURE = "failure"
GENERATION_ERROR_MAX_LENGTH = 500
GENERATION_ITERATION_STAGE_MARKER = "Cahn-Hilliard iteration "
GENERATION_ITERATION_PHASE_NAME = "Cahn-Hilliard iterations"
