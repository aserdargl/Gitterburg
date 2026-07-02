from pathlib import Path
import tomllib

import app_version
import version_display


EXPECTED_APP_VERSION = "1.0"
ROOT_DIR = Path(__file__).resolve().parents[1]
FALLBACK_FILES = (
    "main_ui.py",
    "version_display.py",
    "ui_components/main_window_form_mixin.py",
    "ui_components/main_window_generation_mixin.py",
    "ui_components/main_window_geometry_project_mixin.py",
    "ui_components/main_window_language_audio_mixin.py",
    "ui_components/main_window_mode_state_mixin.py",
)


def test_application_version_sources_match() -> None:
    """Keep runtime, display, and build version sources synchronized."""
    version_file = (ROOT_DIR / "version.txt").read_text(encoding="utf-8").strip()
    project_data = tomllib.loads((ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8"))

    assert app_version.APP_VERSION == EXPECTED_APP_VERSION
    assert version_display.APP_VERSION == EXPECTED_APP_VERSION
    assert version_file == EXPECTED_APP_VERSION
    assert project_data["project"]["version"] == EXPECTED_APP_VERSION


def test_application_version_fallbacks_match() -> None:
    """Fallback version constants must not restore an obsolete version."""
    expected = f'APP_VERSION = "{EXPECTED_APP_VERSION}"'

    for relative_path in FALLBACK_FILES:
        source = (ROOT_DIR / relative_path).read_text(encoding="utf-8")
        assert expected in source
