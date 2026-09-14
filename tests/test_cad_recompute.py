"""Parametric recompute and history tests for the CAD document."""

import unittest

from cad_workspace.cad_recompute_service import CadRecomputeService
from cad_workspace.constants import BOOLEAN_NEW_BODY
from cad_workspace.document import CadDocument
from cad_workspace.ocp_cad_kernel import OcpCadKernel
from cad_workspace.shape_metrics import shape_volume


class CadRecomputeTest(unittest.TestCase):
    """Verify deterministic feature rebuild and snapshot history."""

    def test_parameter_edit_recomputes_and_undo_restores_definition(self) -> None:
        kernel, document = OcpCadKernel(), CadDocument()
        original = kernel.create_box(2.0, 3.0, 4.0).value
        values = {"width": 2.0, "depth": 3.0, "height": 4.0, "x": 0.0, "y": 0.0, "z": 0.0}
        document.commit_primitive(original, "Box", BOOLEAN_NEW_BODY, values)
        document.update_feature_parameters("box:1", {**values, "width": 5.0})
        rebuilt = CadRecomputeService(kernel).recompute(document.ordered_definitions())
        self.assertAlmostEqual(60.0, shape_volume(rebuilt.value))
        document.apply_recomputed_shape(rebuilt.value)
        self.assertTrue(document.undo().is_success)
        self.assertEqual(2.0, document.feature_definitions["box:1"].parameters["width"])
        self.assertTrue(document.redo().is_success)
        self.assertEqual(5.0, document.feature_definitions["box:1"].parameters["width"])


if __name__ == "__main__":
    unittest.main()
