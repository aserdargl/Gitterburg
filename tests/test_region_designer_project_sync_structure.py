"""Exercise project sync rather than checking whether code is reachable text."""

from unittest.mock import Mock

from PySide6.QtWidgets import QComboBox, QDoubleSpinBox
from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from services.region_project_domain import RegionProject, TransitionRecipe
from ui_components.region_designer_preview_mixin import RegionDesignerPreviewMixin


def test_transition_sync_stays_in_project_sync_method(clean_widgets):
    host = RegionDesignerPreviewMixin()
    method = QComboBox()
    method.addItem("Smooth", "smoothstep")
    width = QDoubleSpinBox()
    width.setValue(0.75)
    mesh = QDoubleSpinBox()
    mesh.setValue(0.25)
    transition = TransitionRecipe("A", "B")
    host.project = RegionProject(transitions=[transition])
    host.global_mesh_enabled = False
    host.region_controls = []
    host.merge_controls = [{"method": method, "params": {"blend_width": width}}]
    host._update_merge_titles = Mock()
    host.mesh_value_input = mesh
    host._global_mesh_unit = lambda: "mm"
    host._sync_project_from_table()
    assert transition.method == "smoothstep", "Project sync must apply the selected transition method"
    assert transition.width == 0.75
    assert transition.parameters == {"blend_width": 0.75}
    method.addItem("Other", "other")
    method.setCurrentIndex(1)
    assert host._global_mesh_value_mm() == 0.25
    assert transition.method == "smoothstep", "Reading mesh spacing must not mutate transition settings"
