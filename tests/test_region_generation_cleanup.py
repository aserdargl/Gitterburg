from __future__ import annotations

import ast
from pathlib import Path
import unittest

from ui_components.region_generation_cleanup import RegionGenerationCleanup
from ui_components.region_generation_state_constants import REGION_GENERATION_RESET_VALUES


class AppState:
    """Small app state test double."""


class Button:
    """Small QPushButton test double."""

    def __init__(self) -> None:
        self.enabled = False

    def setEnabled(self, enabled: bool) -> None:
        """Record enabled state."""
        self.enabled = enabled


class Watchdog:
    """Small QTimer test double."""

    def __init__(self) -> None:
        self.stopped = False
        self.deleted = False

    def stop(self) -> None:
        """Record stop calls."""
        self.stopped = True

    def deleteLater(self) -> None:
        """Record delete-later calls."""
        self.deleted = True


class TempDir:
    """Small temporary directory test double."""

    def __init__(self) -> None:
        self.cleaned = False

    def cleanup(self) -> None:
        """Record cleanup calls."""
        self.cleaned = True


class RegionGenerationCleanupTest(unittest.TestCase):
    """Regression tests for Region Studio async generation cleanup."""

    def test_cleanup_restores_ui_and_resets_generation_state(self) -> None:
        """Cleanup must restore buttons, watchdog, temp dir, and state flags."""
        app = _dirty_app()
        button = Button()
        restored = []
        RegionGenerationCleanup(lambda: restored.append(True)).cleanup(app, [button], lambda _obj: True)
        self.assertTrue(button.enabled)
        self.assertTrue(restored)
        self.assertTrue(app.old_watchdog.stopped)
        self.assertTrue(app.old_watchdog.deleted)
        self.assertTrue(app.old_temp_dir.cleaned)
        self.assertEqual(_reset_values(), _current_reset_values(app))

    def test_region_mixin_delegates_cleanup(self) -> None:
        """Region Studio mixin must not own generation state reset details."""
        source = Path("ui_components/region_studio_generation_mixin.py").read_text(encoding="utf-8")
        segment = _function_source(source, "_region_studio_generation_cleanup")
        self.assertIn("self.app.region_generation_cleanup.cleanup", segment)
        self.assertNotIn("_region_generation_process = None", segment)


def _dirty_app() -> AppState:
    app = AppState()
    app.old_watchdog = Watchdog()
    app.old_temp_dir = TempDir()
    app._region_generation_watchdog = app.old_watchdog
    app._region_generation_temp_dir = app.old_temp_dir
    for name, value in REGION_GENERATION_RESET_VALUES:
        setattr(app, name, not value if isinstance(value, bool) else object())
    app._region_generation_watchdog = app.old_watchdog
    app._region_generation_temp_dir = app.old_temp_dir
    return app


def _reset_values() -> dict:
    return dict(REGION_GENERATION_RESET_VALUES)


def _current_reset_values(app: AppState) -> dict:
    return {name: getattr(app, name) for name, _value in REGION_GENERATION_RESET_VALUES}


def _function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            return ast.get_source_segment(source, node) or ""
    return ""


if __name__ == "__main__":
    unittest.main()
