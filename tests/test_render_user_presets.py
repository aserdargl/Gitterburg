"""Regression coverage for user-defined Render preset buttons."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from services.json_render_preset_repository import JsonRenderPresetRepository
from services.render_preset_state import RenderPresetCollection, RenderPresetState
from services.result import Result
from ui_components.render_preset_controls_mixin import RenderPresetControlsMixin


ROOT = Path(__file__).resolve().parents[1]
RENDER_SOURCES = (
    ROOT / "ui_components" / "main_render_settings_window.py",
    ROOT / "ui_components" / "compare_render_controls_mixin.py",
    ROOT / "ui_components" / "compare_camera_export_mixin.py",
)


def test_fixed_lighting_preset_path_does_not_return() -> None:
    """Legacy fixed buttons, values, and hidden render branches must stay absent."""
    source = "\n".join(path.read_text(encoding="utf-8") for path in RENDER_SOURCES)
    for legacy in ("_apply_preset", "_preset_values", "_active_preset", "publication"):
        assert legacy not in source
    for label in ('("Clean",', '("Inspect",', '("Drama",', '("Publish",'):
        assert label not in source


def test_custom_buttons_live_inside_background_and_edit_only_colors() -> None:
    """The Add path must stay in Background without lighting preset controls."""
    window_source = RENDER_SOURCES[0].read_text(encoding="utf-8")
    dialog_source = (
        ROOT / "ui_components" / "render_preset_settings_dialog.py"
    ).read_text(encoding="utf-8")
    assert "_add_render_preset_controls(bg_grid, len(bg_names))" in window_source
    assert "_build_render_preset_box" not in window_source
    assert "Scene Lighting" not in dialog_source
    assert 'form.addRow("Material"' not in dialog_source


def test_render_preset_round_trip_preserves_active_background() -> None:
    """Persisted buttons must restore their order, selection, and colors."""
    preset = _preset("preset-a", "Warm")
    collection = RenderPresetCollection((preset,), preset.identifier)
    with TemporaryDirectory() as directory:
        repository = JsonRenderPresetRepository(Path(directory) / "render.json")
        assert repository.save(collection).is_success
        loaded = repository.load()
    assert loaded.is_success
    assert loaded.value == collection


def test_legacy_render_preset_migrates_background_name_to_colors() -> None:
    """Old preset documents must not revive the removed lighting ownership."""
    legacy = _preset("preset-a", "Warm").to_dict()
    legacy.pop("bottom_color")
    legacy.pop("top_color")
    legacy["background"] = "Dark"
    migrated = RenderPresetState.from_dict(legacy)
    assert migrated.bottom_color == "#0b0b0e"
    assert migrated.top_color == "#1a1b1f"


def test_active_preset_is_automatically_saved_after_background_change() -> None:
    """A selected button must own subsequent background changes."""
    repository = _RecordingRepository()
    probe = _PresetProbe(repository, _preset("preset-a", "Warm"))
    probe._bg_preset = "Slate"
    probe._custom_background_colors = None

    probe._save_active_render_preset()

    saved = repository.saved.presets[0]
    assert saved.bottom_color == "#1c2026"
    assert saved.top_color == "#3d4149"
    assert repository.saved.active_identifier == "preset-a"


def test_right_click_rename_persists_the_new_button_name() -> None:
    """The context-menu rename path must update both the button and storage."""
    repository = _RecordingRepository()
    probe = _PresetProbe(repository, _preset("preset-a", "Warm"))
    with patch(
        "ui_components.render_preset_controls_mixin.QInputDialog.getText",
        return_value=("Analysis", True),
    ):
        probe._rename_render_preset("preset-a")
    assert probe._render_preset_buttons["preset-a"].text == "Analysis"
    assert repository.saved.presets[0].name == "Analysis"


def _preset(identifier: str, name: str) -> RenderPresetState:
    return RenderPresetState(
        identifier=identifier,
        name=name,
        bottom_color="#112233",
        top_color="#ddeeff",
    )


class _PresetProbe(RenderPresetControlsMixin):
    def __init__(self, repository: "_RecordingRepository", preset: RenderPresetState) -> None:
        self._owner = _Owner()
        self._render_preset_repository = repository
        self._render_presets = RenderPresetCollection((preset,), preset.identifier)
        self._restoring_render_preset = False
        self._render_preset_buttons = {preset.identifier: _Button()}
        self._bg_preset = "Studio"
        self._custom_background_colors = None


class _RecordingRepository:
    def __init__(self) -> None:
        self.saved = RenderPresetCollection()

    def save(self, collection: RenderPresetCollection) -> Result[None]:
        self.saved = collection
        return Result.ok(None)


class _Button:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:
        self.text = text


class _Owner:
    status = None
