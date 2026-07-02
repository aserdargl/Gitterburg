from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from constants import OPTIONAL_MAIN_TAB_LABELS, TAB_VISIBILITY_STATE_FILE


def default_optional_tabs_visible() -> bool:
    """Return the default visibility state for optional main tabs."""
    return False


def load_optional_tabs_visible(state_file: Path | None = None) -> bool:
    """Load the shared optional-tab visibility setting."""
    path = state_file or _state_file_path()
    if not path.exists():
        return default_optional_tabs_visible()
    return _optional_tabs_visible(_read_state(path))


def save_optional_tabs_visible(visible: bool, state_file: Path | None = None) -> None:
    """Persist the shared optional-tab visibility setting."""
    path = state_file or _state_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"visible": bool(visible)}, indent=2), encoding="utf-8")


def _optional_tabs_visible(raw: object) -> bool:
    if not isinstance(raw, dict):
        return default_optional_tabs_visible()
    if "visible" in raw:
        return bool(raw["visible"])
    if not any(tab_id in raw for tab_id in OPTIONAL_MAIN_TAB_LABELS):
        return default_optional_tabs_visible()
    legacy_values = [bool(raw.get(tab_id, False)) for tab_id in OPTIONAL_MAIN_TAB_LABELS]
    return all(legacy_values)


def _read_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return state if isinstance(state, dict) else {}


def _state_file_path() -> Path:
    base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    app_data_dir = Path(base_dir) if base_dir else Path.home() / ".gitterburg"
    return app_data_dir / TAB_VISIBILITY_STATE_FILE
