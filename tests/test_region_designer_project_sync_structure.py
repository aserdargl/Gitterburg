from __future__ import annotations

import ast
import unittest
from pathlib import Path


SOURCE_PATH = Path("ui_components/region_designer_preview_mixin.py")


class RegionDesignerProjectSyncStructureTest(unittest.TestCase):
    """Protect Region Designer project synchronization from dead-code regressions."""

    def test_transition_sync_stays_in_project_sync_method(self) -> None:
        """Transition updates must execute before the global mesh helper returns."""
        tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
        project_sync = _method(tree, "_sync_project_from_table")
        mesh_value = _method(tree, "_global_mesh_value_mm")

        self.assertIn("transition.method", ast.unparse(project_sync))
        self.assertNotIn("transition.method", ast.unparse(mesh_value))
        self.assertIsInstance(mesh_value.body[-1], ast.Return)


def _method(tree: ast.Module, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} was not found in {SOURCE_PATH}.")


if __name__ == "__main__":
    unittest.main()

