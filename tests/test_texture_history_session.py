import json
import tempfile
import unittest
from pathlib import Path

from services.texture.history_constants import TEXTURE_HISTORY_OWNER_FILENAME
from services.texture.history_session import TextureHistorySession


class TextureHistorySessionTests(unittest.TestCase):
    """Regression coverage for safe temporary history cleanup."""

    def test_start_removes_orphan_and_preserves_active_peer(self) -> None:
        """Startup must remove dead sessions without touching a live peer."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "history"
            active = _session_directory(root, "active", 42)
            orphan = _session_directory(root, "orphan", 7)
            current = root / "current"
            session = TextureHistorySession(root, current, 99, lambda process_id: process_id == 42)

            self.assertTrue(session.start().is_success)
            self.assertTrue(active.exists())
            self.assertFalse(orphan.exists())
            self.assertTrue(current.exists())

    def test_close_removes_only_current_session(self) -> None:
        """Shutdown must preserve another active application session."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "history"
            active = _session_directory(root, "active", 42)
            current = root / "current"
            session = TextureHistorySession(root, current, 99, lambda process_id: process_id == 42)
            session.start()

            self.assertTrue(session.close().is_success)
            self.assertFalse(current.exists())
            self.assertTrue(active.exists())


def _session_directory(root: Path, name: str, process_id: int) -> Path:
    path = root / name
    path.mkdir(parents=True)
    owner = json.dumps({"process_id": process_id})
    (path / TEXTURE_HISTORY_OWNER_FILENAME).write_text(owner, encoding="utf-8")
    return path

