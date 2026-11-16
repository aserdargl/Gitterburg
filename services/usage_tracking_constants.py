"""Public ingestion configuration; never store a personal API key here."""

POSTHOG_PROJECT_TOKEN = "phc_CsjeJRm4wNQXRQgQSMce6xWM7sMVMErLjost9JZiFcLp"
POSTHOG_CAPTURE_URL = "https://eu.i.posthog.com/i/v0/e/"
USAGE_EVENT_NAME = "gitterburg_active"
USAGE_DATABASE_NAME = "anonymous_usage.sqlite3"
USAGE_REQUEST_TIMEOUT_SECONDS = 4
USAGE_START_DELAY_MS = 2500
USAGE_CHECK_INTERVAL_MS = 60 * 60 * 1000
USAGE_DISABLE_ENVIRONMENT_VARIABLE = "GITTERBURG_DISABLE_TELEMETRY"
