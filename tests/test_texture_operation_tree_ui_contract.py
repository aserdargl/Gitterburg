"""Texture operation commands, metadata, and transient previews."""
from types import SimpleNamespace
from unittest.mock import Mock
import pyvista as pv
from services.texture.operation_descriptor_factory import build_texture_apply_descriptor
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.texture_preview_async_mixin import TexturePreviewAsyncMixin
from test_texture_history_reset_paths import HistoryHost
from source_behavior_fixtures import texture_page_factory as texture_page_factory

def test_texture_page_routes_all_node_commands_through_one_tree_widget(texture_page_factory):
    from ui_components.texture_operation_tree_widget import TextureOperationTreeWidget
    calls = []
    callbacks = {name: (lambda value, key=name: calls.append((key, value))) for name in ("edit_texture_operation_node", "delete_texture_operation_nodes", "undo_texture_operation_node")}
    window, page = texture_page_factory(callbacks=callbacks)
    tree = window.inputs["Texture Studio_operation_tree"]
    assert isinstance(tree, TextureOperationTreeWidget)
    from services.texture.operation_node import TextureOperationNode
    descriptor = build_texture_apply_descriptor("relief", {}, {})
    tree.set_operations((TextureOperationNode("a", descriptor),), 0)
    tree._tree.topLevelItem(0).child(0).setSelected(True)
    for button in tree._buttons.values():
        button.click()
    assert calls == [("edit_texture_operation_node", "a"), ("delete_texture_operation_nodes", ("a",)), ("undo_texture_operation_node", "a")]

def test_texture_commits_record_editable_operation_metadata():
    host = MainWindowGeometryProjectMixin()
    host._record_texture_history = Mock()
    host._clear_texture_preview_cache = Mock()
    host.apply_render_settings = Mock()
    host.selection_controller = Mock()
    host.status = Mock()
    source = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    payload = host._texture_mesh_payload(source)
    options, settings = {"texture_type": "stone"}, {"amplitude": 0.2}
    host._commit_texture_apply((payload, {1}, {"refined": False}), source, {0}, "roughness", options, settings)
    host._record_texture_history.assert_called_once_with(source, {0}, build_texture_apply_descriptor("roughness", options, settings))
    assert host.selection_controller.selected_face_indices == {1}
    assert host.current_mesh.n_cells == source.n_cells
    assert host.texture_preview_source_mesh is None

def test_texture_preview_cannot_record_a_finished_tree_operation():
    host = SimpleNamespace(_preview_texture_displacement=Mock(), _record_texture_history=Mock())
    TexturePreviewAsyncMixin.preview_texture_operation(host)
    TexturePreviewAsyncMixin.set_texture_live_preview_enabled(host, True)
    assert host._preview_texture_displacement.call_count == 2
    host._record_texture_history.assert_not_called()

def test_reset_clears_disk_history_and_element_tree_together():
    host = HistoryHost()
    host._reset_texture_history()
    assert [event for event in host.events if event != "disk"][:2] == ["tree", "controls"]
    host.reset_probe()
