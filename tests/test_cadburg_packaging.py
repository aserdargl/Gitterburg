"""Static release checks for the standalone main2 CAD application."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CadBurgPackagingTest(unittest.TestCase):
    """Keep the exact and mesh kernels inside standalone releases."""

    def test_spec_packages_main2_ocp_and_manifold(self) -> None:
        """CadBurg release must retain every runtime geometry backend."""
        source = (ROOT / "CadBurg.spec").read_text(encoding="utf-8")
        self.assertIn('["main2.py"]', source)
        self.assertIn('for package in ("vtkmodules",)', source)
        self.assertNotIn('("cadquery", "vtkmodules")', source)
        self.assertIn('hiddenimports = ["manifold3d"]', source)
        self.assertIn('get_package_paths("OCP")', source)
        self.assertNotIn("cadquery_modeling_service", source)
        self.assertIn('excluded_accidental_dlls = {"icudt78.dll", "icuuc.dll"}', source)


if __name__ == "__main__":
    unittest.main()
