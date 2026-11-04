"""Section preparation must leave input processing on the GUI thread."""
from time import sleep
from unittest.mock import Mock

import numpy as np

from tests.qt_heartbeat import measure_operation
from tests.test_keyed_background_tasks import TaskHost
from ui_components.region_designer_preview_mixin import RegionDesignerPreviewMixin


def test_section_preparation_is_off_thread(qt_application, monkeypatch):
    class Host(RegionDesignerPreviewMixin, TaskHost):
        pass
    host = Host()
    host.preview_section_enabled = True
    host.preview_section_axis = "Z"
    host.preview_section_position = 0
    host._commit_region_preview = Mock()
    model = Mock(vertices=np.zeros((3, 3)), faces=np.array([[0, 1, 2]]), overlay_info=None)

    def prepare(vertices, faces, overlay, section):
        sleep(.3)
        assert section == (True, "Z", 0)
        return [(0, vertices, faces)]

    monkeypatch.setattr("services.region_preview_geometry.prepare_region_preview", prepare)
    maximum, p95 = measure_operation(lambda: host._render_model(model), lambda: host._commit_region_preview.called)
    assert maximum < 100
    print(f"section preview: max={maximum:.1f}, p95={p95:.1f} ms")
    host.close()


def test_partition_arrays_match_existing_region_ranges():
    from services.region_preview_geometry import prepare_region_preview

    vertices = np.arange(18).reshape(6, 3)
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    overlay = {"mode": "regions", "regions": [{"start": 0, "end": 1}, {"start": 1, "end": 2}]}
    result = prepare_region_preview(vertices, faces, overlay, (False, "Z", 0))
    assert [item[0] for item in result] == [0, 1]
    np.testing.assert_array_equal(result[0][2], faces[:1])
    np.testing.assert_array_equal(result[1][2], faces[1:])
