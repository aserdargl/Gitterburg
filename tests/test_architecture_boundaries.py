from __future__ import annotations

from pathlib import Path

from services.app_data_paths import app_data_file


ROOT = Path(__file__).resolve().parents[1]
APP_DATA_STATE_SERVICES = (
    "services/custom_equation_catalog.py",
    "services/custom_strut_graph.py",
    "services/equation_box_height_state.py",
    "services/file_dialog_history.py",
    "services/window_size_state.py",
)


def test_feature_workbench_owns_shared_mesh_controls() -> None:
    """Main layout must delegate shared mesh controls to the workbench."""
    source = _source("ui_components/main_window_layout.py")
    workbench_source = _source("ui_components/feature_workbench.py")
    sticky_source = _source("ui_components/sticky_actions_bar.py")
    assert "self.feature_workbench = FeatureWorkbench(self)" in source
    assert "def _build_sticky_actions_bar" not in source
    assert "mesh_controls_builder=build_feature_tree_mesh_controls" in workbench_source
    assert "def build_feature_tree_mesh_controls" in sticky_source


def test_main_window_layout_stays_under_modularity_limit() -> None:
    """Main layout should stay below the 1000-line soft split threshold."""
    line_count = len(_source("ui_components/main_window_layout.py").splitlines())
    assert line_count < 1000


def test_geometry_project_mixin_delegates_left_panel_state() -> None:
    """Geometry project behavior must not regain left-panel persistence ownership."""
    source = _source("ui_components/main_window_geometry_project_mixin.py")
    state_source = _source("ui_components/left_panel_state_mixin.py")
    assert "TexturePreviewAsyncMixin, TextureSelectionMixin" in source
    assert "GeometryBackgroundCallbacksMixin" in source
    assert "MainWindowProjectFileMixin, LeftPanelStateMixin)" in source
    assert "def _left_panel_state_path" not in source
    assert "def _collect_left_panel_state" not in source
    assert "app_data_file(LEFT_PANEL_STATE_FILE)" in state_source
    assert "QStandardPaths" not in state_source


def test_geometry_project_mixin_stays_under_modularity_limit() -> None:
    """Geometry project mixin should stay below the 1000-line soft split threshold."""
    line_count = len(_source("ui_components/main_window_geometry_project_mixin.py").splitlines())
    assert line_count < 1000


def test_geometry_project_mixin_delegates_project_state_collection() -> None:
    """Project serialization and restoration must not return to geometry behavior."""
    geometry_source = _source("ui_components/main_window_geometry_project_mixin.py")
    state_source = _source("ui_components/main_window_project_state_mixin.py")
    restore_source = _source("ui_components/main_window_project_restore_mixin.py")
    assert "def collect_project_state" not in geometry_source
    assert "def apply_project_state" not in geometry_source
    assert "def collect_project_state" in state_source
    assert "def apply_project_state" in restore_source


def test_mode_state_delegates_mode_value_collection() -> None:
    """Mode-state navigation must not regain mode-specific value dispatch."""
    state_source = _source("ui_components/main_window_mode_state_mixin.py")
    collector_source = _source("ui_components/main_window_mode_value_mixin.py")
    assert "CadRegionMeshMixin" in state_source
    assert "FdmBackgroundOperationsMixin" in state_source
    assert "MainWindowModeValueMixin" in state_source
    assert "def _collect_mode_values" not in state_source
    assert "def _collect_mode_values" in collector_source
    assert len(state_source.splitlines()) < 1000


def test_mode_state_delegates_cad_region_mesh_behavior() -> None:
    """Mode navigation must not regain CAD-region mesh application behavior."""
    state_source = _source("ui_components/main_window_mode_state_mixin.py")
    cad_mesh_source = _source("ui_components/cad_region_mesh_mixin.py")
    assert "def apply_sticky_mesh_to_cad_regions" not in state_source
    assert "def _style_sticky_cad_mesh_button" not in state_source
    assert "def apply_sticky_mesh_to_cad_regions" in cad_mesh_source
    assert "def _style_sticky_cad_mesh_button" in cad_mesh_source


def test_mode_page_builder_delegates_specialized_dispatch() -> None:
    """The page builder must not regain specialized mode condition chains."""
    builder_source = _source("ui_components/mode_pages.py")
    registry_source = _source("ui_components/mode_page_registry.py")
    dispatch_block = builder_source.split("def create_mode_page", 1)[1]
    dispatch_block = dispatch_block.split("scroll, _, layout", 1)[0]
    assert "self._registry.resolve(self, mode)" in dispatch_block
    assert 'mode == "Texture Studio"' not in dispatch_block
    assert "DEFAULT_MODE_PAGE_REGISTRY" in registry_source


def test_multiple_page_delegates_persisted_state_helpers() -> None:
    """Multiple page construction must not regain embedded/grid persistence."""
    page_source = _source("ui_components/multiple_page.py")
    embedded_source = _source("ui_components/multiple_embedded_state_mixin.py")
    grid_source = _source("ui_components/multiple_grid_state_mixin.py")
    assert "MultipleEmbeddedStateMixin" in page_source
    assert "def _embedded_mode_values" not in page_source
    assert "def _embedded_mode_values" in embedded_source
    assert "def _default_multiple_sample" not in page_source
    assert "def _default_multiple_sample" in grid_source
    assert len(page_source.splitlines()) < 1000


def test_render_scalar_delegates_settings_menu() -> None:
    """Scalar rendering must not regain display-menu construction behavior."""
    render_source = _source("ui_components/render_scalar_mixin.py")
    settings_source = _source("ui_components/render_scalar_settings_mixin.py")
    assert "RenderScalarMixin(RenderScalarSettingsMixin)" in render_source
    assert "def _show_display_scalar_settings_menu" not in render_source
    assert "def _show_display_scalar_settings_menu" in settings_source
    assert len(render_source.splitlines()) < 1000


def test_core_layer_has_no_service_dependencies() -> None:
    """Core numerical modules must not depend on application services."""
    for path in (ROOT / "core").glob("*.py"):
        assert "from services" not in path.read_text(encoding="utf-8"), path.name


def test_cpu_parallel_policy_has_one_core_calculation() -> None:
    """Service runtime settings may configure but not duplicate core policy."""
    core_source = _source("core/cpu_parallel_policy.py")
    service_source = _source("services/cpu_parallel_policy.py")
    assert "def cpu_parallel_workers" in core_source
    assert "core_cpu_parallel_workers(" in service_source
    assert "ceil(" not in service_source


def test_left_panel_state_uses_public_multiple_workspace_contract() -> None:
    """State persistence must not call the page builder's private API."""
    source = _source("ui_components/left_panel_state_mixin.py")
    assert '"store_selected_multiple_sample"' in source
    assert '"_store_selected_multiple_sample"' not in source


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
