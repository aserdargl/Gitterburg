from __future__ import annotations

import unittest

import numpy as np

from services.region_attachment import attach_region
from services.region_attachment_constants import (
    ATTACHMENT_GAP,
    ATTACHMENT_OVERLAP,
    ATTACHMENT_TOUCH,
)
from services.region_attachment_request import RegionAttachmentRequest
from services.region_geometry_loader import region_geometry_bounds
from services.region_geometry_spec import axis_box_geometry
from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_repository import region_project_from_dict, region_project_to_dict


BASE_MIN = (0.0, 0.0, 0.0)
BASE_MAX = (10.0, 20.0, 30.0)
CHILD_LENGTHS = (4.0, 6.0, 8.0)


class RegionAttachmentTests(unittest.TestCase):
    def test_touch_places_child_on_each_global_axis_side(self) -> None:
        cases = (("X-", 0, -1), ("X+", 0, 1), ("Y-", 1, -1),
                 ("Y+", 1, 1), ("Z-", 2, -1), ("Z+", 2, 1))
        for direction, axis, sign in cases:
            with self.subTest(direction=direction):
                self._assert_touch(direction, axis, sign)

    def test_gap_keeps_regions_separate_without_contact(self) -> None:
        project = _project()
        child = _attached_value(project, _request("X+", ATTACHMENT_GAP, 2.0))
        minimum, _ = region_geometry_bounds(child)
        self.assertAlmostEqual(12.0, minimum[0])
        self.assertEqual([], project.transitions)

    def test_overlap_creates_contact_with_penetration_tolerance(self) -> None:
        project = _project()
        child = _attached_value(project, _request("Z-", ATTACHMENT_OVERLAP, 3.0))
        _, maximum = region_geometry_bounds(child)
        self.assertAlmostEqual(3.0, maximum[2])
        self.assertAlmostEqual(3.0, project.transitions[0].contact_tolerance)

    def test_attachment_round_trip_does_not_restore_file_input(self) -> None:
        project = _project()
        child = _attached_value(project, _request("Y+", ATTACHMENT_TOUCH))
        restored = region_project_from_dict(region_project_to_dict(project)).regions[1]
        self.assertEqual("", restored.input)
        self.assertEqual(child.geometry, restored.geometry)
        self.assertEqual(child.attachment, restored.attachment)

    def test_invalid_overlap_leaves_project_unchanged(self) -> None:
        project = _project()
        request = RegionAttachmentRequest("Z+", ATTACHMENT_OVERLAP, CHILD_LENGTHS, 8.0)
        result = attach_region(project, 0, request)
        self.assertFalse(result.is_success)
        self.assertIn("Overlap", result.error or "")
        self.assertEqual(1, len(project.regions))
        self.assertEqual([], project.transitions)

    def test_zero_gap_is_rejected_without_mutation(self) -> None:
        project = _project()
        result = attach_region(project, 0, _request("X+", ATTACHMENT_GAP))
        self.assertFalse(result.is_success)
        self.assertEqual(1, len(project.regions))

    def test_structured_attachment_uses_contact_safe_mesh_spacing(self) -> None:
        project = _project()
        project.regions[0].mesh = 1.0
        child = _attached_value(project, _request("X+", ATTACHMENT_TOUCH))
        self.assertAlmostEqual(0.2, child.mesh)

    def _assert_touch(self, direction: str, axis: int, sign: int) -> None:
        project = _project()
        child = _attached_value(project, _request(direction, ATTACHMENT_TOUCH))
        minimum, maximum = region_geometry_bounds(child)
        expected = BASE_MAX[axis] if sign > 0 else BASE_MIN[axis]
        actual = minimum[axis] if sign > 0 else maximum[axis]
        self.assertAlmostEqual(expected, actual)
        self.assertEqual(("R1", "R2"), (project.transitions[0].left, project.transitions[0].right))


def _project() -> RegionProject:
    recipe = RegionRecipe("R1", "", geometry=axis_box_geometry(BASE_MIN, BASE_MAX), cell=2.0)
    return RegionProject(regions=[recipe])


def _request(direction: str, placement: str, distance: float = 0.0) -> RegionAttachmentRequest:
    return RegionAttachmentRequest(direction, placement, CHILD_LENGTHS, distance)


def _attached_value(project, request) -> RegionRecipe:
    result = attach_region(project, 0, request)
    if not result.is_success or result.value is None:
        raise AssertionError(result.error)
    return result.value


if __name__ == "__main__":
    unittest.main()
