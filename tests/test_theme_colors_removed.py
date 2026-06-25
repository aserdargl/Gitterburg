from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _read_source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_settings_dialog_does_not_build_theme_colors_group() -> None:
    source = _read_source("ui_components/appearance_theme_mixin.py")

    assert "Theme Colors" not in source
    assert "_set_theme_color" not in source
    assert "_reset_theme_color" not in source
    assert "_add_theme_color_row" not in source


def test_project_state_no_longer_persists_or_loads_theme_colors() -> None:
    source = _read_source("ui_components/main_window_geometry_project_mixin.py")

    assert '"theme_colors"' not in source
    assert "appearance.get(\"theme_colors\")" not in source
    assert "_apply_theme()" not in source


def test_runtime_theme_uses_fixed_internal_palette_name() -> None:
    main_source = _read_source("main_ui.py")
    navigation_source = _read_source("ui_components/navigation.py")

    assert "self.ui_theme = self._default_ui_theme()" in main_source
    assert "theme_colors" not in main_source
    assert "theme_colors" not in navigation_source

