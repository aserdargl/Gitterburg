"""Central attachment dispatch and procedural geometry loading."""

from unittest.mock import Mock, patch

import numpy as np
from PySide6.QtWidgets import QPushButton
from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from source_slice_ui_fixtures import region_card as _region_card

region_card = _region_card


def test_region_studio_add_uses_central_attachment_use_case(region_card):
    from services.result import Result
    from ui_components import region_attachment_mixin as module

    builder, recipe, control, card = region_card
    builder._region_studio_open_attachment = Mock()
    button = next(button for button in card.findChildren(QPushButton) if button.text() == "Add")
    button.click()
    builder._region_studio_open_attachment.assert_called_once_with(0)
    builder._region_studio_attachment_added = Mock()
    handle, request, child = object(), object(), object()
    with patch.object(module, "attachment_request", return_value=request), patch.object(module, "attach_region", return_value=Result.ok(child)) as attach:
        builder._region_studio_commit_attachment(0, handle)
    attach.assert_called_once_with(builder.app.region_studio_project, 0, request)
    builder._region_studio_attachment_added.assert_called_once_with(child)


def test_procedural_geometry_does_not_reintroduce_direct_file_loading():
    from services.import_preview_mesh import load_region_import_preview
    from services.region_project_fields import _combined_imported_geometry
    from services.region_project_domain import RegionProject, RegionRecipe
    from services.region_geometry_spec import axis_box_geometry

    recipe = RegionRecipe("Generated", "must-not-open.stl", geometry=axis_box_geometry((1, 2, 3), (3, 5, 7)))
    with patch("services.import_geometry.load_imported_geometry", side_effect=AssertionError("Procedural regions must not read a CAD file")):
        preview = load_region_import_preview([recipe])
        geometry, minimum, lengths = _combined_imported_geometry(RegionProject(regions=[recipe]))
    np.testing.assert_allclose(preview.mesh.bounds, (1, 3, 2, 5, 3, 7))
    np.testing.assert_allclose(lengths, (2, 3, 4))
    np.testing.assert_allclose(minimum, (1, 2, 3))
    assert geometry.mesh.n_cells == preview.mesh.n_cells
