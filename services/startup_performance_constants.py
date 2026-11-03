"""Constants for persistent application-startup timing diagnostics."""

from services.app_data_paths import diagnostic_log_dir


STARTUP_LOG_DIRECTORY_NAME = "logs"
STARTUP_LOG_FILENAME = "startup_performance.jsonl"
STARTUP_LOGGER_NAME = "gitterburg.startup_performance"
STARTUP_LOG_MAX_BYTES = 2 * 1024 * 1024
STARTUP_LOG_BACKUP_COUNT = 3
STARTUP_EVENT_STARTED = "startup_started"
STARTUP_EVENT_STEP_COMPLETED = "startup_step_completed"
STARTUP_EVENT_COMPLETED = "startup_completed"
STARTUP_OUTCOME_SUCCESS = "success"
STARTUP_OUTCOME_FAILURE = "failure"
DEVELOPMENT_LOG_PATH = (
    diagnostic_log_dir()
    / STARTUP_LOG_FILENAME
)

