from pathlib import Path
import tomllib

import app_version
import version_display


EXPECTED_APP_VERSION = "1.1"
ROOT_DIR = Path(__file__).resolve().parents[1]
FALLBACK_FILES = (
    "main_ui.py",
    "version_display.py",
    "ui_components/main_window_form_mixin.py",
    "ui_components/main_window_generation_mixin.py",
    "ui_components/main_window_geometry_project_mixin.py",
    "ui_components/main_window_language_audio_mixin.py",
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


def test_release_version_updates_all_source_mirrors(tmp_path, monkeypatch) -> None:
    """A future release must update metadata and every fallback with version.txt."""
    import build_setup

    for relative_path in (*FALLBACK_FILES, "pyproject.toml"):
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text((ROOT_DIR / relative_path).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(build_setup, "ROOT", tmp_path)
    monkeypatch.setattr(build_setup, "VERSION_FILE", tmp_path / "version.txt")
    monkeypatch.setattr(build_setup, "APP_VERSION_FILE", tmp_path / "app_version.py")

    build_setup.write_version("V2.3", sequence=42)

    assert (tmp_path / "version.txt").read_text() == "2.3"
    assert build_setup.normalize_version("") == "V2.3"
    namespace = {}
    exec((tmp_path / "app_version.py").read_text(), namespace)
    assert namespace["APP_VERSION"] == "2.3"
    assert namespace["APP_UPDATE_SEQUENCE"] == 42
    project = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert project["project"]["version"] == "2.3"
    for relative_path in FALLBACK_FILES:
        assert 'APP_VERSION = "2.3"' in (tmp_path / relative_path).read_text(encoding="utf-8")


def test_build_tools_are_installed_from_shared_extra(monkeypatch) -> None:
    """Packagers install the build extra without duplicating tool requirements."""
    import build_setup
    from unittest.mock import Mock

    run = Mock()
    monkeypatch.setattr(build_setup.subprocess, "run", run)
    build_setup.ensure_build_dependencies()
    project = tomllib.loads((ROOT_DIR / "pyproject.toml").read_text())["project"]
    run.assert_called_once_with(
        [build_setup.sys.executable, "-m", "pip", "install", *project["optional-dependencies"]["build"]],
        check=True,
    )
