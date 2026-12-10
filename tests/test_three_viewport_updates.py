from types import SimpleNamespace
from unittest.mock import Mock

import vtk

from ui_components import three_viewport
from ui_components.three_viewport import ThreeViewport


def test_camera_and_light_motion_publish_view_without_rebuilding_scene():
    renderer = vtk.vtkRenderer()
    actor = vtk.vtkActor()
    renderer.AddActor(actor)
    light = vtk.vtkLight()
    renderer.AddLight(light)
    send = Mock()
    viewport = SimpleNamespace(
        window=SimpleNamespace(GetRenderers=lambda: [renderer]),
        meshes={},
        previous_scene=None,
        previous_views=None,
        _actor=lambda actor, _: {"opacity": actor.GetProperty().GetOpacity()},
        _annotations=ThreeViewport._annotations,
        _update_status=Mock(),
        page=lambda: SimpleNamespace(runJavaScript=send),
    )

    ThreeViewport._publish(viewport)
    assert send.call_args_list[0].args[0].startswith("window.viewport?.setFrame(")
    scene = viewport.previous_scene
    old_view = viewport.previous_views[0]

    send.reset_mock()
    renderer.GetActiveCamera().Azimuth(20)
    light.SetPosition(1, 2, 3)
    ThreeViewport._publish(viewport)
    assert send.call_args_list[0].args[0].startswith("window.viewport?.setView(")
    assert viewport.previous_scene is scene
    assert viewport.previous_views[0]["view"] != old_view["view"]
    assert viewport.previous_views[0]["lights"][0]["position"] == (1, 2, 3)

    send.reset_mock()
    ThreeViewport._publish(viewport)
    assert all(".set" not in call.args[0] for call in send.call_args_list)

    send.reset_mock()
    actor.GetProperty().SetOpacity(0.5)
    ThreeViewport._publish(viewport)
    assert send.call_args_list[0].args[0].startswith("window.viewport?.setFrame(")


def test_first_frame_waits_for_the_javascript_bridge(monkeypatch):
    monkeypatch.setattr(three_viewport, "isValid", lambda _: True)
    send = Mock()
    viewport = SimpleNamespace(
        enabled=True,
        initialized=False,
        failed=False,
        startup=SimpleNamespace(elapsed=lambda: 200),
        timer=Mock(),
        _schedule=Mock(),
        _publish=Mock(),
        _report_failure=Mock(),
        page=lambda: SimpleNamespace(runJavaScript=send),
    )
    viewport._update_status = lambda response: ThreeViewport._update_status(viewport, response)

    ThreeViewport._sync(viewport)
    viewport._publish.assert_not_called()
    callback = send.call_args.args[1]
    callback('{"status":null}')
    viewport.timer.start.assert_called_once_with(50)

    callback('{"status":"initialized"}')
    viewport._schedule.assert_called_once()
    ThreeViewport._sync(viewport)
    viewport._publish.assert_called_once()

    viewport.startup.elapsed = lambda: 9000
    callback('{"status":"loading","meshes":[]}')
    viewport._report_failure.assert_not_called()
    assert viewport.timer.start.call_count == 2


def test_renderer_startup_error_is_reported_immediately(monkeypatch):
    monkeypatch.setattr(three_viewport, "isValid", lambda _: True)
    viewport = SimpleNamespace(enabled=True, failed=False, _report_failure=Mock())

    ThreeViewport._update_status(viewport, '{"status":"Error creating WebGL context."}')

    viewport._report_failure.assert_called_once_with("Error creating WebGL context.")
