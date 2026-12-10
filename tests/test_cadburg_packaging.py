"""Static release checks for the standalone main2 CAD application."""

import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _initial_hiddenimports(source: str) -> list[str]:
    """Return the string literals in the spec's top-level hiddenimports list."""
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.List)
                and any(isinstance(target, ast.Name) and target.id == "hiddenimports" for target in node.targets)):
            return [item.value for item in node.value.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, str)]
    return []


class CadBurgPackagingTest(unittest.TestCase):
    """Keep the exact and mesh kernels inside standalone releases."""

    def test_spec_packages_main2_ocp_and_manifold(self) -> None:
        """CadBurg release must retain every runtime geometry backend."""
        source = (ROOT / "CadBurg.spec").read_text(encoding="utf-8")
        self.assertIn('["main2.py"]', source)
        self.assertIn('for package in ("vtkmodules",)', source)
        self.assertNotIn('("cadquery", "vtkmodules")', source)
        self.assertIn("manifold3d", _initial_hiddenimports(source))
        self.assertIn('get_package_paths("OCP")', source)
        self.assertNotIn("cadquery_modeling_service", source)
        self.assertIn('excluded_accidental_dlls = {"icudt78.dll", "icuuc.dll"}', source)


if __name__ == "__main__":
    unittest.main()
