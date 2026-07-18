from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_custom_strut_editor_is_not_exposed_from_settings() -> None:
    """The removed Settings path must not return."""
    source = (ROOT / "ui_components" / "appearance_theme_mixin.py").read_text()
    assert "custom_strut_editor_button" not in source
    assert "_open_custom_strut_editor" not in source


def test_custom_strut_editor_is_owned_by_lattice_selector() -> None:
    """The Lattice selector must own the contextual editor action."""
    source = (ROOT / "ui_components" / "mode_pages.py").read_text(encoding="utf-8")
    assert "self._add_custom_strut_editor_button(selector_layout, mode)" in source
    assert "text == CUSTOM_STRUT_ITEM" in source
