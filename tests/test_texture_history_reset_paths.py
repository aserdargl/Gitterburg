from pathlib import Path


def test_all_replacement_paths_use_shared_texture_history_reset() -> None:
    """Clear, import, and project restore must remove the old undo path."""
    selection_source = _source("ui_components/texture_selection_mixin.py")
    geometry_source = _source("ui_components/main_window_geometry_project_mixin.py")
    restore_source = _source("ui_components/main_window_project_restore_mixin.py")

    assert "self._reset_texture_history()" in _function(selection_source, "_commit_texture_geometry")
    assert "self._reset_texture_history()" in _function(geometry_source, "_clear_current_model_state")
    assert "self._reset_texture_history()" in _function(restore_source, "apply_project_state")
    assert "self.texture_history.reset()" in _function(selection_source, "_reset_texture_history")


def _source(relative_path: str) -> str:
    return Path(relative_path).read_text(encoding="utf-8")


def _function(source: str, name: str) -> str:
    marker = f"def {name}"
    start = source.index(marker)
    line_start = source.rfind("\n", 0, start) + 1
    indentation = source[line_start:start]
    next_function = source.find(f"\n{indentation}def ", start + len(marker))
    return source[start:] if next_function < 0 else source[start:next_function]
