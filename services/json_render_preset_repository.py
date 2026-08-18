"""JSON persistence for user-defined Render presets."""

from __future__ import annotations

import json
from pathlib import Path

from services.render_preset_constants import RENDER_PRESET_STATE_VERSION
from services.render_preset_state import RenderPresetCollection
from services.result import Result


class JsonRenderPresetRepository:
    """Stores Render presets in one versioned JSON document."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> Result[RenderPresetCollection]:
        """Load presets, returning an empty collection when no file exists."""
        if not self._path.exists():
            return Result.ok(RenderPresetCollection())
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            return self._parse(raw)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            return Result.fail(str(error))

    def save(self, collection: RenderPresetCollection) -> Result[None]:
        """Atomically persist all Render presets."""
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            document = collection.to_dict(RENDER_PRESET_STATE_VERSION)
            temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self._path)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            return Result.fail(str(error))
        return Result.ok(None)

    @staticmethod
    def _parse(raw: object) -> Result[RenderPresetCollection]:
        if not isinstance(raw, dict):
            return Result.fail("Render preset state must be a JSON object.")
        if raw.get("version") not in {1, RENDER_PRESET_STATE_VERSION}:
            return Result.fail("Unsupported Render preset state version.")
        if not isinstance(raw.get("presets"), list):
            return Result.fail("Render preset list is missing.")
        return Result.ok(RenderPresetCollection.from_dict(raw))
