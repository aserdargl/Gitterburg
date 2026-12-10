from pathlib import Path
import sys
import tomllib

import pytest

import app_version
import app_version_fallback
import version_display
from setup_release_version import NUMERIC_VERSION, version_label


ROOT_DIR = Path(__file__).resolve().parents[1]
FALLBACK_FILES = (
    "application_entry.py",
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

    # version.txt holds the release label chosen by build_setup.write_version; named
    # releases such as "2026 1.3" are valid labels, not only bare numeric versions.
    assert version_file == version_label(version_file)
    assert app_version.APP_VERSION == version_file
    assert version_display.APP_VERSION == version_file
    assert app_version_fallback.APP_VERSION == version_file
    project_version = project_data["project"]["version"]
    if NUMERIC_VERSION.fullmatch(version_file):
        assert project_version == version_file
    else:
        # Package metadata keeps the last numeric release for named releases.
        assert NUMERIC_VERSION.fullmatch(project_version)


def test_application_version_fallbacks_match() -> None:
    """Fallback version constants must not restore an obsolete version."""
    import ast

    for relative_path in FALLBACK_FILES:
        source = (ROOT_DIR / relative_path).read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert any(
            isinstance(node, ast.ImportFrom) and node.module == "app_version_fallback"
            and any(alias.name == "APP_VERSION" for alias in node.names)
            for node in ast.walk(tree)
        )
    assert app_version_fallback.read_app_version() == (
        app_version.APP_VERSION, app_version.APP_UPDATE_SEQUENCE,
    )


@pytest.mark.parametrize("frozen", [False, True])
def test_missing_generated_version_uses_adjacent_version_file(tmp_path, monkeypatch, frozen) -> None:
    """Read the source or PyInstaller bundle's version without generated metadata."""
    bundle = tmp_path / "_internal" if frozen else tmp_path
    bundle.mkdir(exist_ok=True)
    (bundle / "version.txt").write_text("2.7\n", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "app_version", None)
    monkeypatch.setattr(app_version_fallback, "__file__", str(bundle / "app_version_fallback.py"))
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    if frozen:
        monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert app_version_fallback.read_app_version() == ("2.7", 0)


@pytest.mark.parametrize("spec_name", ["Gitterburg.spec", "Kafes.spec"])
def test_frozen_build_includes_version_file(spec_name) -> None:
    """Both application bundles must retain the runtime fallback data."""
    import ast

    tree = ast.parse((ROOT_DIR / spec_name).read_text(encoding="utf-8"))
    expected = ast.dump(ast.parse('datas.append(("version.txt", "."))').body[0].value)
    assert any(ast.dump(node) == expected for node in ast.walk(tree))



def test_release_version_updates_metadata_without_rewriting_consumers(tmp_path, monkeypatch) -> None:
    """Future releases update generated metadata and leave shared imports intact."""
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
        assert (tmp_path / relative_path).read_text(encoding="utf-8") == (ROOT_DIR / relative_path).read_text(encoding="utf-8")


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
