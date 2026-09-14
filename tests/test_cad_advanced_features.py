"""Exact BRep tests for advanced main2 CAD features."""

import unittest

from cad_workspace.models import ProfileKind, SketchProfile
from cad_workspace.ocp_cad_kernel import OcpCadKernel
from cad_workspace.shape_metrics import shape_volume


class CadAdvancedFeaturesTest(unittest.TestCase):
    """Verify advanced features produce valid exact CAD solids."""

    def setUp(self) -> None:
        self.kernel = OcpCadKernel()

    def test_revolve_sweep_and_loft_create_valid_solids(self) -> None:
        rectangle = SketchProfile(ProfileKind.RECTANGLE, (4.0, -1.5), (6.0, 1.5))
        circle = SketchProfile(ProfileKind.CIRCLE, (0.0, 0.0), (1.0, 0.0))
        results = (
            self.kernel.revolve(rectangle, 360.0),
            self.kernel.sweep(circle, 20.0, 8.0),
            self.kernel.loft(circle, 10.0, 2.0),
        )
        for result in results:
            self.assertTrue(result.is_success, result.error)
            self.assertTrue(self.kernel.validate(result.value).is_success)

    def test_selected_face_shell_and_linear_pattern_change_volume(self) -> None:
        box = self.kernel.create_box(10.0, 10.0, 10.0).value
        shell = self.kernel.shell(box, 1.0, 6)
        pattern = self.kernel.linear_pattern(self.kernel.create_box(2.0, 2.0, 2.0).value, 3, (4.0, 0.0, 0.0))
        self.assertTrue(shell.is_success, shell.error)
        self.assertLess(shape_volume(shell.value), shape_volume(box))
        self.assertAlmostEqual(24.0, shape_volume(pattern.value))


if __name__ == "__main__":
    unittest.main()
