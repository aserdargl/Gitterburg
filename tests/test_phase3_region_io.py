"""Phase-three region project I/O responsiveness and content regressions."""
from time import sleep
from unittest.mock import Mock

import pytest

from services.region_project_domain import RegionProject
from services.region_project_repository import load_region_project, save_region_project
from tests.qt_heartbeat import measure_operation
from tests.test_keyed_background_tasks import TaskHost
from ui_components.region_designer_table_mixin import RegionDesignerTableMixin
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin


@pytest.mark.parametrize("studio", [False, True])
def test_region_open_does_not_block(qt_application, monkeypatch, studio):
    project = RegionProject(regions=[], transitions=[])

    def read(_path):
        sleep(.3)
        return project

    if studio:
        class Host(MainWindowModeStateMixin, TaskHost):
            pass
        host = Host()
        host.open_region_studio = Mock()
        host.page_builder = Mock()
        monkeypatch.setattr("services.region_project_repository.load_region_project", read)
        def start():
            return host.open_region_studio_project("test.json")
        def finished():
            return getattr(host, "region_studio_project", None) is project
    else:
        class Host(RegionDesignerTableMixin, TaskHost):
            pass
        host = Host()
        host._populate_table = Mock()
        monkeypatch.setattr("ui_components.region_designer_table_mixin.load_region_project", read)
        def start():
            return host.load_project("test.json")
        def finished():
            return getattr(host, "project", None) is project
    maximum, p95 = measure_operation(start, finished)
    assert maximum < 100
    print(f"region open studio={studio}: max={maximum:.1f}, p95={p95:.1f} ms")
    host.close()


def test_region_save_snapshot_and_round_trip(qt_application, monkeypatch, tmp_path):
    class Host(RegionDesignerTableMixin, TaskHost):
        pass
    host = Host()
    path = tmp_path / "region.json"
    host.project = RegionProject(regions=[], transitions=[], output="original.stl")
    host.project_path = str(path)
    host._sync_project_from_table = Mock()
    completed = []

    def write(project, filename):
        sleep(.3)
        save_region_project(project, filename)
        completed.append(True)

    monkeypatch.setattr("ui_components.region_designer_table_mixin.save_region_project", write)

    def start():
        host.save_project()
        host.project.output = "changed.stl"

    maximum, p95 = measure_operation(start, lambda: bool(completed) and not host._background_tasks)
    assert maximum < 100
    assert load_region_project(path).output == "original.stl"
    print(f"region save: max={maximum:.1f}, p95={p95:.1f} ms")
    host.close()
