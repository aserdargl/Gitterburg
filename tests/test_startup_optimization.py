"""Regression coverage for the optimized desktop startup path."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from source_behavior_fixtures import clean_widgets as clean_widgets


ROOT = Path(__file__).resolve().parents[1]


def test_main_ui_does_not_import_generation_or_cad_engines() -> None:
    """Main UI import must leave heavy generation and CAD engines deferred."""
    script = (
        "import main_ui,sys;"
        "names=('services.model_generator_service','services.model_service','OCP',"
        "'services.advanced_porous_generators');"
        "print(any(name in sys.modules for name in names))"
    )
    result = _run_python(script)
    assert result.stdout.strip() == "False"


def test_texture_package_defers_public_implementations() -> None:
    """Texture package import must not eagerly load geometry operations."""
    script = (
        "import services.texture,sys;"
        "print('services.texture.subdivision' in sys.modules)"
    )
    result = _run_python(script)
    assert result.stdout.strip() == "False"


def test_update_worker_does_not_load_generation_engine() -> None:
    """Update checks must remain independent from model generation imports."""
    script = (
        "import sys;"
        "from services.worker_composition import build_default_worker_factory;"
        "build_default_worker_factory().create_update_check_worker('1.0',0);"
        "print('services.model_generator_service' in sys.modules)"
    )
    result = _run_python(script)
    assert result.stdout.strip() == "False"


def test_dialogs_and_audio_are_created_on_first_use(clean_widgets, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PySide6.QtWidgets import QDialog
    from ui_components.appearance_theme_mixin import AppearanceThemeMixin
    from ui_components.appearance_section_mixin import AppearanceSectionMixin
    from main_ui import GitterburgApp
    host = SimpleNamespace(theme_dialog=None, appearance_dialog=None, apply_language=Mock())
    def build_theme():
        host.theme_dialog = QDialog()
    def build_appearance():
        host.appearance_dialog = QDialog()
    host._build_theme_dialog = Mock(side_effect=build_theme)
    host._build_appearance_dialog = Mock(side_effect=build_appearance)
    for _ in range(2):
        AppearanceThemeMixin.open_theme_dialog(host)
        AppearanceSectionMixin.open_appearance_dialog(host)
    host._build_theme_dialog.assert_called_once_with()
    host._build_appearance_dialog.assert_called_once_with()
    assert host.theme_dialog.isVisible() and host.appearance_dialog.isVisible()
    callbacks = []
    monkeypatch.setattr("main_ui.QTimer.singleShot", lambda delay, callback: callbacks.append(callback))
    startup = SimpleNamespace(current_main_tab="lattice", check_for_updates_silent=Mock(), _init_audio_players=Mock())
    for name in ("_refresh_sound_button", "switch_main_tab", "apply_language", "_refresh_action_button_styles", "_refresh_input_button_styles", "_refresh_input_text_styles", "_apply_global_form_control_style", "_normalize_button_layout", "_restore_left_panel_state"):
        setattr(startup, name, Mock())
    GitterburgApp._finish_startup(startup)
    startup._init_audio_players.assert_not_called()
    assert callbacks == [startup.check_for_updates_silent]


def test_packaging_filters_non_runtime_test_modules() -> None:
    """Release collection must exclude package tests and optional VTK adapters."""
    source = _source("Gitterburg.spec")
    assert "filter_submodules=runtime_submodule" in source
    assert '"vtkmodules.web"' in source
    assert '"vtkmodules.wx"' in source


def _run_python(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def _build_right_panel(source: str) -> str:
    return source.split("def build_right_panel", 1)[1].split("def resizeEvent", 1)[0]


def _open_block(source: str, function_name: str) -> str:
    return source.split(f"def {function_name}", 1)[1].split("\n        def ", 1)[0]


def _finish_startup(source: str) -> str:
    return source.split("def _finish_startup", 1)[1].split("def tr", 1)[0]
