from __future__ import annotations

from pathlib import Path

from services.app_data_paths import app_data_file


ROOT = Path(__file__).resolve().parents[1]
APP_DATA_STATE_SERVICES = (
    "services/custom_equation_catalog.py",
    "services/custom_strut_graph.py",
    "services/equation_box_height_state.py",
    "services/file_dialog_history.py",
    "services/sketch_export.py",
    "services/window_size_state.py",
)


def test_main_window_layout_delegates_sticky_actions_bar() -> None:
    """Main layout must not regain the sticky action bar implementation."""
    source = _source("ui_components/main_window_layout.py")
    sticky_source = _source("ui_components/sticky_actions_bar.py")
    assert "build_sticky_actions_bar(self, layout)" in source
    assert "def _build_sticky_actions_bar" not in source
    assert "def build_sticky_actions_bar" in sticky_source


def test_main_window_layout_stays_under_modularity_limit() -> None:
    """Main layout should stay below the 1000-line soft split threshold."""
    line_count = len(_source("ui_components/main_window_layout.py").splitlines())
    assert line_count < 1000


def test_geometry_project_mixin_delegates_left_panel_state() -> None:
    """Geometry project behavior must not regain left-panel persistence ownership."""
    source = _source("ui_components/main_window_geometry_project_mixin.py")
    state_source = _source("ui_components/left_panel_state_mixin.py")
    assert "class MainWindowGeometryProjectMixin(LeftPanelStateMixin)" in source
    assert "def _left_panel_state_path" not in source
    assert "def _collect_left_panel_state" not in source
    assert "app_data_file(LEFT_PANEL_STATE_FILE)" in state_source
    assert "QStandardPaths" not in state_source


def test_geometry_project_mixin_stays_under_modularity_limit() -> None:
    """Geometry project mixin should stay below the 1000-line soft split threshold."""
    line_count = len(_source("ui_components/main_window_geometry_project_mixin.py").splitlines())
    assert line_count < 1000


def test_state_services_use_central_app_data_path() -> None:
    """State services must not restore scattered Qt app-data path lookups."""
    for relative_path in APP_DATA_STATE_SERVICES:
        source = _source(relative_path)
        assert "QStandardPaths" not in source
        assert ".gitterburg" not in source


def test_central_app_data_path_has_no_qt_dependency() -> None:
    """The app-data path owner must stay independent from the UI toolkit."""
    source = _source("services/app_data_paths.py")
    assert "PySide6" not in source
    assert "QStandardPaths" not in source


def test_app_data_file_migrates_legacy_roaming_state(monkeypatch, tmp_path: Path) -> None:
    """Existing state in the old Qt root path should move to the central owner."""
    roaming = tmp_path / "Roaming"
    legacy_file = roaming / "state.json"
    legacy_file.parent.mkdir(parents=True)
    legacy_file.write_text('{"saved": true}', encoding="utf-8")
    monkeypatch.delenv("GITTERBURG_APP_DATA_DIR", raising=False)
    monkeypatch.setenv("APPDATA", str(roaming))

    target = app_data_file("state.json")

    assert target == roaming / "Gitterburg" / "state.json"
    assert target.read_text(encoding="utf-8") == '{"saved": true}'


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")
