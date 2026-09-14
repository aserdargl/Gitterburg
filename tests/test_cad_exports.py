"""Exact STEP/XDE and manufacturing 3MF export tests."""

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader

from cad_workspace.cad_export_service import CadExportService
from cad_workspace.ocp_cad_kernel import OcpCadKernel


class CadExportsTest(unittest.TestCase):
    """Verify all main2 export routes create readable artifacts."""

    def test_exact_step_xde_and_3mf_exports(self) -> None:
        kernel = OcpCadKernel()
        service = CadExportService(kernel)
        shape = kernel.create_box(2.0, 3.0, 4.0).value
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            step = service.export_step(root / "plain.step", shape)
            xde = service.export_xde_step(root / "metadata.step", shape, "Box1")
            three_mf = service.export_3mf(root / "mesh.3mf", shape, "Box1")
            self.assertTrue(step.is_success, step.error)
            self.assertTrue(xde.is_success, xde.error)
            self.assertTrue(three_mf.is_success, three_mf.error)
            self.assertTrue(_step_is_readable(step.value))
            self.assertIn("Box1", xde.value.read_text(encoding="latin-1"))
            with ZipFile(three_mf.value) as package:
                model = package.read("3D/3dmodel.model").decode("utf-8")
            self.assertIn('metadata name="Application">Gitterburg', model)
            self.assertIn('object id="1" type="model" name="Box1"', model)


def _step_is_readable(path: Path) -> bool:
    reader = STEPControl_Reader()
    return reader.ReadFile(str(path)) == IFSelect_RetDone


if __name__ == "__main__":
    unittest.main()
