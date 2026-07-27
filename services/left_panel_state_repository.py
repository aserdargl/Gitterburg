"""Persistent storage for serialized left-panel state."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from services.result import Result


class LeftPanelStateRepository:
    """Reads and writes left-panel state through Result envelopes."""

    def load(self, path: Path) -> Result[dict[str, Any] | None]:
        """Load a state document, returning None when no valid state exists."""
        if not path.exists():
            return Result.ok(None)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return Result.fail(str(error))
        return Result.ok(state) if isinstance(state, dict) else Result.fail("Left-panel state must be a JSON object.")

    def save(self, path: Path, state: dict[str, Any]) -> Result[None]:
        """Save a state document and expose write errors to the caller."""
        try:
            path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        except OSError as error:
            return Result.fail(str(error))
        return Result.ok(None)

