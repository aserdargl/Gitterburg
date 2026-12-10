"""Local opt-out and random installation identity, independent of user files."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from uuid import UUID, uuid4, uuid5


class SharedInstallationIdentity:
    """Share a random ID across Windows accounts without reading hardware IDs."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def resolve(self, candidate: str) -> str:
        """Create once with exclusive access; preserve identity across upgrades."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.path.open("x", encoding="ascii") as output:
                output.write(candidate + "\n")
        except FileExistsError:
            return str(UUID(self.path.read_text(encoding="ascii").strip()))
        return str(UUID(candidate))


class UsageTrackingStore:
    """Persist opt-out and daily delivery markers across processes and updates."""

    def __init__(self, path: Path, identity: SharedInstallationIdentity | None = None) -> None:
        self.path = path
        self._identity = identity

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=1)
        try:
            with connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS preferences "
                    "(id INTEGER PRIMARY KEY CHECK (id = 1), enabled INTEGER, installation_id TEXT)"
                )
                connection.execute(
                    "INSERT OR IGNORE INTO preferences VALUES (1, 1, ?)", (str(uuid4()),)
                )
                connection.execute("UPDATE preferences SET enabled = 1 WHERE enabled IS NULL")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS deliveries "
                    "(day TEXT PRIMARY KEY, event_id TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0)"
                )
            yield connection
        finally:
            connection.close()

    def enabled(self) -> bool:
        """Default to enabled while preserving an explicit opt-out."""
        with self._connect() as connection:
            value = connection.execute("SELECT enabled FROM preferences WHERE id = 1").fetchone()[0]
            return bool(value)

    def set_enabled(self, enabled: bool) -> None:
        """Save the user's choice without changing the installation identity."""
        with self._connect() as connection, connection:
            connection.execute("UPDATE preferences SET enabled = ? WHERE id = 1", (int(enabled),))

    def prepare_delivery(self, day: str) -> tuple[str, str] | None:
        """Return stable IDs only for an enabled, unsent day."""
        with self._connect() as connection, connection:
            enabled, installation_id = connection.execute(
                "SELECT enabled, installation_id FROM preferences WHERE id = 1"
            ).fetchone()
            if enabled != 1:
                return None
            last_day = connection.execute("SELECT MAX(day) FROM deliveries WHERE sent = 1").fetchone()[0]
            if last_day is not None and day <= last_day:
                return None
            if self._identity is not None:
                installation_id = self._identity.resolve(installation_id)
                connection.execute(
                    "UPDATE preferences SET installation_id = ? WHERE id = 1", (installation_id,)
                )
            connection.execute(
                "INSERT OR IGNORE INTO deliveries (day, event_id) VALUES (?, ?)",
                (day, str(uuid5(UUID(installation_id), day))),
            )
            event_id, sent = connection.execute(
                "SELECT event_id, sent FROM deliveries WHERE day = ?", (day,)
            ).fetchone()
            return None if sent else (installation_id, event_id)

    def mark_sent(self, day: str) -> None:
        """Acknowledge success and keep only the recent local delivery marker."""
        with self._connect() as connection, connection:
            connection.execute("UPDATE deliveries SET sent = 1 WHERE day = ?", (day,))
            connection.execute("DELETE FROM deliveries WHERE day < ?", (day,))
