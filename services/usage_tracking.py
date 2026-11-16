"""Explicit anonymous daily usage, with no automatic SDK data collection."""

from collections.abc import Callable
from datetime import datetime, timezone
import json
import os
import sqlite3
from threading import Lock
from typing import Protocol
from urllib.request import Request, urlopen

from services.result import Result
from services.usage_tracking_constants import (
    POSTHOG_CAPTURE_URL, POSTHOG_PROJECT_TOKEN, USAGE_DISABLE_ENVIRONMENT_VARIABLE,
    USAGE_EVENT_NAME, USAGE_REQUEST_TIMEOUT_SECONDS,
)
from services.usage_tracking_store import UsageTrackingStore


class UsageTransport(Protocol):
    """An injectable delivery boundary for offline verification."""

    def send(self, payload: dict) -> Result[None]: ...


class PostHogUsageTransport:
    """Send only the supplied event to the public EU ingestion endpoint."""

    def __init__(self, open_url: Callable = urlopen) -> None:
        self._open_url = open_url

    def send(self, payload: dict) -> Result[None]:
        request = Request(
            POSTHOG_CAPTURE_URL, data=json.dumps(payload).encode("ascii"), method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "Gitterburg-Usage"},
        )
        try:
            with self._open_url(request, timeout=USAGE_REQUEST_TIMEOUT_SECONDS) as response:
                if not 200 <= response.status < 300:
                    return Result.fail("Usage delivery was not accepted.")
                if json.loads(response.read(4096)).get("status") not in (1, "Ok"):
                    return Result.fail("Usage delivery was not accepted.")
            return Result.ok(None)
        except (OSError, ValueError, AttributeError):
            return Result.fail("Usage delivery is unavailable.")


def usage_tracking_disabled() -> bool:
    """Honor the administrator's network opt-out before any storage or request."""
    return os.environ.get(USAGE_DISABLE_ENVIRONMENT_VARIABLE, "").lower() in {"1", "true", "yes"}


class UsageTrackingService:
    """Record one successful daily event unless the user opts out."""

    def __init__(
        self, store: UsageTrackingStore, transport: UsageTransport,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._store = store
        self._transport = transport
        self._clock = clock
        self._lock = Lock()

    def enabled(self) -> Result[bool]:
        """Read opt-out without allowing storage errors to affect the application."""
        if usage_tracking_disabled():
            return Result.ok(False)
        try:
            return Result.ok(self._store.enabled())
        except (OSError, sqlite3.Error):
            return Result.fail("Usage preference could not be read.")

    def set_enabled(self, enabled: bool) -> Result[None]:
        """Persist the preference; this method never sends an event."""
        try:
            self._store.set_enabled(enabled)
            return Result.ok(None)
        except (OSError, sqlite3.Error):
            return Result.fail("Usage preference could not be saved.")

    def record_activity(self, app_version: str) -> Result[bool]:
        """Send today's anonymous event; leave failures eligible for a later retry."""
        if usage_tracking_disabled() or not self._lock.acquire(blocking=False):
            return Result.ok(False)
        try:
            return self._record_activity(app_version)
        except (OSError, sqlite3.Error, ValueError):
            return Result.fail("Usage state is unavailable.")
        finally:
            self._lock.release()

    def _record_activity(self, app_version: str) -> Result[bool]:
        day = self._clock().astimezone(timezone.utc).date().isoformat()
        delivery = self._store.prepare_delivery(day)
        if delivery is None:
            return Result.ok(False)
        installation_id, event_id = delivery
        payload = {
            "api_key": POSTHOG_PROJECT_TOKEN, "event": USAGE_EVENT_NAME,
            "distinct_id": installation_id, "uuid": event_id,
            "timestamp": f"{day}T00:00:00Z",
            "properties": {
                "app": "Gitterburg", "app_version": app_version, "usage_day": day,
                "$set": {"app": "Gitterburg", "app_version": app_version},
                "$process_person_profile": True, "location_scope": "country",
            },
        }
        result = self._transport.send(payload)
        if not result.is_success:
            return Result.fail(result.error or "Usage delivery failed.")
        self._store.mark_sent(day)
        return Result.ok(True)
