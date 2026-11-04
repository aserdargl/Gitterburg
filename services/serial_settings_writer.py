"""Coalesced serial persistence with a bounded final drain."""
from __future__ import annotations

from collections import OrderedDict
from threading import Condition, Thread
from time import monotonic

SETTINGS_FLUSH_TIMEOUT_SECONDS = 0.05
SETTINGS_COALESCE_SECONDS = 0.02


class SerialSettingsWriter:
    """Write detached snapshots in order; retain only the newest queued key."""

    def __init__(self):
        self._condition = Condition()
        self._pending = OrderedDict()
        self._active = None
        self._thread = None
        self.errors = {}

    def submit(self, key, snapshot, write):
        """Queue an owned snapshot without touching the filesystem."""
        with self._condition:
            self._pending[key] = (snapshot, write)
            if self._thread is None:
                self._thread = Thread(target=self._run, name="settings-writer", daemon=True)
                self._thread.start()
            self._condition.notify_all()

    def pending_snapshot(self, key):
        """Read the newest queued value before its disk write completes."""
        with self._condition:
            if key in self._pending:
                return self._pending[key][0]
            if self._active is not None and self._active[0] == key:
                return self._active[1]
        return None

    def flush(self, timeout=SETTINGS_FLUSH_TIMEOUT_SECONDS):
        """Wait at most timeout seconds, returning whether every write completed."""
        deadline = monotonic() + timeout
        with self._condition:
            while self._pending or self._active is not None:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return False
                self._condition.notify_all()
                self._condition.wait(remaining)
        return True

    def is_idle(self):
        """Return whether shutdown can release this writer without waiting."""
        with self._condition:
            return not self._pending and self._active is None

    def _run(self):
        while True:
            with self._condition:
                while not self._pending:
                    self._condition.wait()
                self._condition.wait(SETTINGS_COALESCE_SECONDS)
                key, (snapshot, write) = self._pending.popitem(last=False)
                self._active = (key, snapshot)
            try:
                result = write(snapshot)
                error = getattr(result, "error", None)
            except Exception as exc:
                error = str(exc)
            with self._condition:
                if error:
                    self.errors[key] = error
                else:
                    self.errors.pop(key, None)
                self._active = None
                self._condition.notify_all()


settings_writer = SerialSettingsWriter()
