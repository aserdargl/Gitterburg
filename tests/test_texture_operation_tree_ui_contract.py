"""Source-level guardrails for the Texture Studio element tree wiring."""

from pathlib import Path


def test_texture_page_routes_all_node_commands_through_one_tree_widget() -> None:
    """Edit, delete, and undo must remain connected at the shared page insertion point."""
    source = _source("ui_components/texture_studio_mixin.py")
    assert "TextureOperationTreeWidget(" in source
    assert "self.app.edit_texture_operation_node" in source
    assert "self.app.delete_texture_operation_nodes" in source
    assert "self.app.undo_texture_operation_node" in source


def test_texture_commits_record_editable_operation_metadata() -> None:
    """The old anonymous Apply history route must not return."""
    source = _source("ui_components/main_window_geometry_project_mixin.py")
    commit = source.split("def _commit_texture_apply", 1)[1].split("def _texture_apply_status", 1)[0]
    assert "build_texture_apply_descriptor" in commit
    assert "_record_texture_history(source, selected, descriptor)" in commit
    assert "_record_texture_history(source, selected)" not in commit


def test_texture_preview_cannot_record_a_finished_tree_operation() -> None:
    """Preview and Live paths must stay transient until Apply commits."""
    preview_source = _source("ui_components/texture_preview_async_mixin.py")
    apply_source = _source("ui_components/main_window_geometry_project_mixin.py")
    preview = preview_source.split("def preview_texture_operation", 1)[1].split("def _capture_texture_preview_source", 1)[0]
    apply_commit = apply_source.split("def _commit_texture_apply", 1)[1].split("def _texture_apply_status", 1)[0]
    assert "_record_texture_history" not in preview
    assert "_record_texture_history(source, selected, descriptor)" in apply_commit


def test_reset_clears_disk_history_and_element_tree_together() -> None:
    """A replacement source mesh must not expose stale operation nodes."""
    source = _source("ui_components/texture_selection_mixin.py")
    reset = source.split("def _reset_texture_history", 1)[1].split("def _update_texture_history_controls", 1)[0]
    assert "self.texture_history.reset()" in reset
    assert "self.texture_operation_tree.reset()" in reset


def _source(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")
