"""Verify that the Three.js bridge preserves the topology of plate meshes."""

from struct import unpack_from
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from services.mesh_chunk import MeshChunk
from services.fdm_toolpath_preview import INFILL, WALLS, ToolpathLayer, ToolpathPreview
from services.fdm_plate import OrcaBed
from services.sla_plate import SlaBed, SlaSpecimen
from source_behavior_fixtures import clean_widgets  # noqa: F401
from ui_components.build_plate_orbit import BuildPlateOrbit
from ui_components.plate_surface_drawing import PlatePartDrawing
from ui_components.plate_webgl_bed import plate_bed_geometry
from ui_components import plate_webgl_view
from ui_components.plate_webgl_view import PlateWebView, encode_plate_mesh, encode_toolpaths


@pytest.mark.usefixtures("clean_widgets")
def test_plate_paint_defers_web_preview_to_the_event_loop(monkeypatch):
    sync = Mock()
    monkeypatch.setattr(BuildPlateOrbit, "_sync_web_preview", sync)
    orbit = BuildPlateOrbit(SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[], frames=[]))
    orbit.resize(320, 240)
    orbit.show()
    QApplication.processEvents()
    sync.reset_mock()

    orbit.update()
    orbit.render(QPixmap(orbit.size()))
    sync.assert_not_called()

    QApplication.processEvents()
    sync.assert_called_once()


def test_area_overlay_sends_latest_pointer_frame_and_clears_after_release(monkeypatch):
    monkeypatch.setattr(plate_webgl_view, "isValid", lambda _: True)
    send = Mock()
    view = SimpleNamespace(
        parentWidget=object(), page=SimpleNamespace(runJavaScript=send),
        enabled=True, initialized=True, failed=False,
        area_overlay=None, area_overlay_sent=None, area_overlay_inflight=False,
    )
    view._send_area_overlay = lambda: PlateWebView._send_area_overlay(view)
    view._area_overlay_drawn = lambda result: PlateWebView._area_overlay_drawn(view, result)

    PlateWebView.set_area_overlay(view, {"points": [[10, 10]]})
    PlateWebView.set_area_overlay(view, {"points": [[10, 10], [20, 20]]})
    PlateWebView.set_area_overlay(view, {"points": [[10, 10], [30, 30]]})
    assert send.call_count == 1
    send.call_args.args[1](None)
    assert send.call_count == 2
    assert send.call_args.args[0] == 'window.plate.setAreaOverlay({"points": [[10, 10], [30, 30]]})'

    PlateWebView.set_area_overlay(view, None)
    send.call_args.args[1](None)
    assert send.call_count == 3
    assert send.call_args.args[0] == "window.plate.setAreaOverlay(null)"


def test_full_resolution_payload_uses_original_vertices_and_indices():
    vertices = np.array(((10, 20, 30), (12, 20, 30), (10, 24, 30), (10, 20, 35)), dtype=np.float64)
    faces = np.array(((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)), dtype=np.int32)
    specimen = SlaSpecimen("Part", (10, 20, 30), (2, 4, 5), MeshChunk(vertices, faces), False)
    drawing = PlatePartDrawing(specimen, (0, 0, 0), 0xff000000, 0xffffffff, None, None)

    payload = encode_plate_mesh(drawing)
    assert unpack_from("<IIII", payload) == (1, len(vertices), faces.size, 0)
    uploaded = np.frombuffer(payload, dtype="<f4", count=vertices.size, offset=16).reshape(-1, 3)
    uploaded_faces = np.frombuffer(payload, dtype="<u4", offset=16 + uploaded.nbytes).reshape(-1, 3)
    np.testing.assert_array_equal(uploaded + specimen.lower, vertices)
    np.testing.assert_array_equal(uploaded_faces, faces)
    np.testing.assert_array_equal(specimen.source.faces, faces)


@pytest.mark.parametrize("snap_step", [None, 2.5])
def test_plate_floor_and_grid_preserve_excluded_areas(snap_step):
    bed = OrcaBed(
        ((0, 0), (100, 0), (100, 100), (0, 100)),
        (((40, 40), (60, 40), (60, 60), (40, 60)),),
        100,
    )
    data = plate_bed_geometry(bed, (0, 0, 100, 100), (), 1, snap_step=snap_step)
    assert len(data["regions"]) == 1
    assert [set(hole) for hole in data["regions"][0]["holes"]] == [set(bed.excluded[0])]
    vertical_center = [point for point in data["grid"] if point[0] == 50]
    assert vertical_center == [(50, 0), (50, 40), (50, 60), (50, 100)]


def test_toolpath_payload_keeps_role_ranges_through_empty_layers():
    walls = np.array([[1, 2, 3, 4]])
    infill = np.array([[5, 6, 7, 8], [9, 10, 11, 12]])
    data = ToolpathPreview((ToolpathLayer(.25, {WALLS: walls}), ToolpathLayer(.5, {INFILL: infill}),
                            ToolpathLayer(.75, {WALLS: walls})), (0, 0, 12, 12))
    payload = encode_toolpaths(data, (WALLS, INFILL))
    assert unpack_from("<4I", payload) == (0, 1, 1, 2)
    vertices = np.frombuffer(payload, dtype="<f4", count=12, offset=16).reshape(-1, 3)
    np.testing.assert_array_equal(vertices, [[1, 2, .25], [3, 4, .25], [1, 2, .75], [3, 4, .75]])
    assert unpack_from("<4I", payload, 16 + vertices.nbytes) == (0, 0, 2, 2)
    np.testing.assert_array_equal(np.frombuffer(payload, dtype="<f4", offset=32 + vertices.nbytes).reshape(-1, 3),
                                  [[5, 6, .5], [7, 8, .5], [9, 10, .5], [11, 12, .5]])
