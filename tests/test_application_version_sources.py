from pathlib import Path
import tomllib

import app_version
import version_display


EXPECTED_APP_VERSION = "1.0"
ROOT_DIR = Path(__file__).resolve().parents[1]


def test_application_version_sources_match() -> None:
    """Keep runtime, display, and build version sources synchronized."""
    version_file = (ROOT_DIR / "version.txt").read_text(encoding="utf-8").strip()
    project_data = tomllib.loads((ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8"))

    assert app_version.APP_VERSION == EXPECTED_APP_VERSION
    assert version_display.APP_VERSION == EXPECTED_APP_VERSION
    assert version_file == EXPECTED_APP_VERSION
    assert project_data["project"]["version"] == EXPECTED_APP_VERSION
