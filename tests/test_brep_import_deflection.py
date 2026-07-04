from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

from services.brep_import_settings import (
    BREP_IMPORT_DEFLECTION_MAX_MM,
    load_brep_linear_deflection,
    save_brep_linear_deflection,
)
from services.step_geometry_reader import read_step_geometry


class BrepImportSettingsTest(unittest.TestCase):
    """Saved deflection round-trips and is clamped to valid bounds."""

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "settings.json"
            save_brep_linear_deflection(0.25, state)
            self.assertAlmostEqual(load_brep_linear_deflection(state), 0.25)

    def test_out_of_range_value_is_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "settings.json"
            stored = save_brep_linear_deflection(9999.0, state)
            self.assertEqual(stored, BREP_IMPORT_DEFLECTION_MAX_MM)


class BrepDeflectionEffectTest(unittest.TestCase):
    """Finer deflection must tessellate a curved surface into more triangles."""

    def test_finer_deflection_yields_more_triangles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cylinder.step"
            _write_cylinder_step(path)
            _, coarse_faces = read_step_geometry(path, 2.0)
            _, fine_faces = read_step_geometry(path, 0.05)
            self.assertGreater(len(fine_faces), len(coarse_faces))


def _write_cylinder_step(path: Path) -> None:
    shape = BRepPrimAPI_MakeCylinder(5.0, 20.0).Shape()
    writer = STEPControl_Writer()
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise RuntimeError("Could not transfer cylinder to STEP.")
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError("Could not write cylinder STEP.")


if __name__ == "__main__":
    unittest.main()
