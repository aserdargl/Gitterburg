"""Measured continuous-interaction worker and rendering boundaries."""
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pyvista as pv
import pytest
import vtk
from PySide6.QtCore import QThread, QTimer
from vtk.util.numpy_support import numpy_to_vtk

from services.render_export import export_render_window
from services.render_scheduler import request_render, request_plotter_render
from tests.qt_heartbeat import measure_operation
from tests.test_keyed_background_tasks import TaskHost
from ui_components.texture_preview_async_mixin import TexturePreviewAsyncMixin


def test_render_burst_coalesces_across_callers(qt_application):
    window = Mock()
    plotter = SimpleNamespace(window=window, render=window.Render)
    def start():
        for _ in range(100):
            request_render(window)
            request_plotter_render(plotter)
    measure_operation(start, lambda: window.Render.call_count > 0)
    assert window.Render.call_count == 1


class TextureHost(TexturePreviewAsyncMixin, TaskHost):
    def __init__(self):
        super().__init__()
        self.current_mode = "Texture Studio"
        self.inputs = {}
        self.texture_preview_source_mesh = object()
        self.version = 0
        self.delivered = []

    def _preview_texture_displacement(self):
        self._start_async_texture_preview({0})

    def _build_texture_preview_task(self, faces, key):
        version = self.version
        def work():
            assert QThread.currentThread() != self.thread()
            sleep(.3)
            return version
        return work

    def _finish_async_texture_preview(self, value):
        assert QThread.currentThread() == self.thread()
        self.delivered.append(value)


def test_texture_debounce_latest_wins_and_latency(qt_application):
    host = TextureHost()
    def start():
        host._preview_texture_displacement()
        def edit():
            host.version = 2
            for _ in range(20):
                host.schedule_texture_preview()
        QTimer.singleShot(30, edit)
    maximum, _ = measure_operation(start, lambda: bool(host.delivered))
    assert host.delivered == [2]
    assert maximum < 100
    print(f"texture max={maximum:.1f} ms")


def test_normals_worker_latency_and_affinity(qt_application, monkeypatch):
    import ui_components.render_surface_normals as normals_module
    host = TaskHost()
    mesh = pv.Cube().triangulate()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(mesh)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    original = vtk.vtkPolyDataNormals
    def slow_normals():
        assert QThread.currentThread() != host.thread()
        sleep(.3)
        return original()
    monkeypatch.setattr(vtk, "vtkPolyDataNormals", slow_normals)
    done, bindings = [], {}
    def commit():
        assert QThread.currentThread() == host.thread()
        done.append(True)
    maximum, _ = measure_operation(
        lambda: normals_module.prepare_render_normals_async([SimpleNamespace(actor=actor)], bindings, host, commit),
        lambda: bool(done),
    )
    assert maximum < 100
    assert mapper in bindings
    assert mesh.point_data.get("Normals") is not None
    assert mapper.GetInput() != mesh
    normals_module.restore_render_normals(bindings)
    mapper.Update()
    assert mapper.GetInput() == mesh
    assert not bindings
    print(f"normals max={maximum:.1f} ms")


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_export_equal_bytes_and_worker_latency(qt_application, monkeypatch, tmp_path, fmt):
    import services.render_export as module
    host = TaskHost()
    image = vtk.vtkImageData()
    image.SetDimensions(8, 8, 1)
    pixels = np.arange(8 * 8 * 3, dtype=np.uint8).reshape(-1, 3)
    image.GetPointData().SetScalars(numpy_to_vtk(pixels, deep=True))
    old = tmp_path / f"old.{fmt.lower()}"
    new = tmp_path / f"new.{fmt.lower()}"
    from constants import VIEWPORT_EXPORT_JPEG_QUALITY
    producer = vtk.vtkTrivialProducer()
    producer.SetOutput(image)
    writer = vtk.vtkPNGWriter() if fmt == "PNG" else vtk.vtkJPEGWriter()
    if fmt == "JPEG":
        writer.SetQuality(VIEWPORT_EXPORT_JPEG_QUALITY)
    writer.SetFileName(str(old))
    writer.SetInputConnection(producer.GetOutputPort())
    writer.Write()
    image_filter = Mock()
    image_filter.GetOutput.return_value = image
    monkeypatch.setattr(vtk, "vtkWindowToImageFilter", lambda: image_filter)
    original = module.write_captured_image
    def slow_write(*args):
        assert QThread.currentThread() != host.thread()
        sleep(.3)
        original(*args)
    monkeypatch.setattr(module, "write_captured_image", slow_write)
    window = Mock()
    window.GetRenderers.return_value = None
    done = []
    def capture():
        assert QThread.currentThread() == host.thread()
        export_render_window(window, str(new), fmt, submit_write=lambda work: host.submit_background("export", work, done.append))
    maximum, _ = measure_operation(capture, lambda: bool(done))
    assert maximum < 100
    assert new.read_bytes() == old.read_bytes()
    print(f"export {fmt} max={maximum:.1f} ms")


def test_region_render_latest_wins_and_latency(qt_application, monkeypatch):
    import services.render_preparation as preparation
    from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
    from ui_components.render_scalar_mixin import RenderScalarMixin

    class RegionHost(RenderCameraSceneMixin, RenderScalarMixin, TaskHost):
        def __init__(self):
            super().__init__()
            self.current_mesh = pv.Cube().triangulate()
            self.current_model = None
            self.regions = [{"start": 0, "end": 4}]
            self.designer_render_enabled = True
            self.delivered = []
        def _region_overlay_for_display(self):
            return {"mode": "regions", "regions": self.regions}
        def _sequential_overlay_for_display(self):
            return None
        def _scalar_overlay_enabled(self):
            return False
        def apply_render_settings(self, reset_camera):
            assert QThread.currentThread() == self.thread()
            self.delivered.append(self._prepared_region_parts[0].n_cells)

    host = RegionHost()
    original = preparation.prepare_region_surfaces
    def slow_prepare(*args):
        assert QThread.currentThread() != host.thread()
        sleep(.3)
        return original(*args)
    monkeypatch.setattr(preparation, "prepare_region_surfaces", slow_prepare)
    def start():
        host._schedule_region_render_preparation(host.current_mesh, False)
        host.regions = [{"start": 0, "end": 8}]
        host._schedule_region_render_preparation(host.current_mesh, False)
    maximum, _ = measure_operation(start, lambda: bool(host.delivered))
    assert host.delivered == [8]
    assert maximum < 100
    print(f"render regions max={maximum:.1f} ms")


def test_selection_preparation_latency_and_cached_hover(qt_application):
    from tests.test_surface_interaction_controller import _controller, _actor_for
    host = TaskHost()
    controller, picker, _, _, _ = _controller()
    original = controller._virtual_surface_builder
    def slow_builder(bounds):
        assert QThread.currentThread() != host.thread()
        sleep(.3)
        return original(bounds)
    controller._virtual_surface_builder = slow_builder
    actor = _actor_for(pv.Cube())
    maximum, _ = measure_operation(
        lambda: controller.set_targets_async([actor], host.submit_background),
        lambda: bool(controller._targets),
    )
    assert maximum < 100
    target = next(iter(controller._targets.values()))
    assert len(target.face_surfaces) == 6
    picker.actor, picker.cell_id = target.selection_actor, 0
    controller.set_enabled(True, render=False)
    controller.pointer_move((0, 0))
    assert controller._hover_actor is not None
    print(f"selection max={maximum:.1f} ms")
    controller.cleanup()


def test_hover_pick_throttle_preserves_clicks(qt_application, monkeypatch):
    import services.surface_interaction_controller as module
    from tests.test_surface_interaction_controller import _enabled_controller
    controller, picker, _, _, _ = _enabled_controller()
    now = [0.0]
    monkeypatch.setattr(module, "monotonic", lambda: now[0])
    controller._schedule_trailing_hover = Mock()
    for index in range(100):
        controller.pointer_move((index, index))
    assert picker.pick_count == 1
    now[0] = 0.034
    controller.pointer_move((100, 100))
    assert picker.pick_count == 2
    controller.pointer_press((100, 100))
    controller.pointer_release((100, 100), True)
    assert picker.pick_count == 3


@pytest.mark.parametrize("path", ["render", "texture", "selection", "export"])
def test_injected_synchronous_baseline(qt_application, path):
    done = []
    maximum, _ = measure_operation(lambda: (sleep(.3), done.append(True)), lambda: bool(done))
    assert maximum >= 250
    print(f"{path} synchronous baseline max={maximum:.1f} ms")


def test_prepared_region_colors_match_original_rules():
    from ui_components.render_color_preparation import prepare_cell_colors
    from ui_components.render_scalar_mixin import RenderScalarMixin
    from vtk.util.numpy_support import vtk_to_numpy
    source = pv.Cube().triangulate()
    overlay = {"mode": "regions", "regions": [
        {"start": 0, "end": 6, "color": "#345678", "invisibility": 25},
        {"start": 6, "end": 12, "color": "#abcdef"},
    ]}
    owner = RenderScalarMixin()
    owner._region_overlay_for_display = lambda: overlay
    owner.multiple_selected_index = 1
    original = []
    owner._set_direct_cell_rgba_colors = lambda mesh, values: original.append(values)
    assert owner._apply_region_cell_colors(SimpleNamespace(ncells=source.n_cells))
    prepared = prepare_cell_colors(source, overlay, None, (True, 1))
    np.testing.assert_array_equal(vtk_to_numpy(prepared), original[0])


def test_advanced_chunk_materialization_is_responsive(qt_application, monkeypatch):
    import services.render_preparation as preparation
    from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
    from services.mesh_chunk import MeshChunk
    class Host(RenderCameraSceneMixin, TaskHost):
        def apply_render_settings(self, reset_camera):
            assert QThread.currentThread() == self.thread()
            self.committed = True
    host = Host()
    source = pv.Cube().triangulate()
    host.current_model = SimpleNamespace(
        mesh_chunks=(MeshChunk(source.points.copy(), source.regular_faces.copy()),),
        profile={}, vertices=np.empty((0, 3)), faces=np.empty((0, 3), dtype=np.int32),
    )
    host.committed = False
    original = preparation.prepare_materialized_mesh
    def slow_prepare(model):
        assert QThread.currentThread() != host.thread()
        sleep(.3)
        return original(model)
    monkeypatch.setattr(preparation, "prepare_materialized_mesh", slow_prepare)
    maximum, _ = measure_operation(
        lambda: host._materialize_chunks_for_advanced_render(), lambda: host.committed,
    )
    assert maximum < 100
    assert not host.current_model.mesh_chunks
    assert host.current_mesh.n_cells == source.n_cells
    print(f"chunk materialization max={maximum:.1f} ms")


def test_render_settings_export_uses_background_owner(monkeypatch):
    from ui_components.compare_camera_export_mixin import CompareCameraExportMixin
    import ui_components.compare_camera_export_mixin as module
    host = CompareCameraExportMixin()
    host._plotter = object()
    host._owner = SimpleNamespace(export_viewport=Mock())
    monkeypatch.setattr(module, "get_save_file_name", lambda *args: "render.png")
    host._save_figure()
    host._owner.export_viewport.assert_called_once_with("PNG", "render.png")
