from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SERVICES = ROOT / "services"
MAIN_WINDOW_GENERATION_PATH = ROOT / "ui_components" / "main_window_generation_mixin.py"


def _imports_from(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


class WorkerSolidBoundariesTest(unittest.TestCase):
    """Regression checks for worker dependency boundaries."""

    def test_generation_worker_depends_on_protocols(self) -> None:
        """Generation worker must not import concrete generation services."""
        imports = _imports_from(SERVICES / "generation_worker.py")
        self.assertIn("services.model_generator_protocol", imports)
        self.assertIn("services.runtime_configurator_protocol", imports)
        self.assertNotIn("services.performance_runtime", imports)

    def test_generation_worker_does_not_read_request_dict_keys(self) -> None:
        tree = ast.parse((SERVICES / "generation_worker.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript):
                self.assertFalse(isinstance(node.value, ast.Name) and node.value.id == "request")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertFalse(isinstance(node.func.value, ast.Name) and node.func.value.id == "request" and node.func.attr == "get")

    def test_main_ui_generation_flow_uses_typed_request(self) -> None:
        tree = ast.parse(MAIN_WINDOW_GENERATION_PATH.read_text(encoding="utf-8"))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "build" and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "generation_request_builder" for node in ast.walk(tree)))
        builder = ast.parse((SERVICES / "generation_request_builder.py").read_text(encoding="utf-8"))
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "GenerationRequest" for node in ast.walk(builder)))
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "request":
                self.assertNotIn(getattr(node.slice, "value", None), ("preview", "generation_id"))

    def test_update_workers_have_one_class_per_file(self) -> None:
        """Update check and download workers must live in focused files."""
        check_tree = ast.parse((SERVICES / "update_check_worker.py").read_text(encoding="utf-8"))
        download_tree = ast.parse((SERVICES / "update_download_worker.py").read_text(encoding="utf-8"))
        self.assertEqual(["UpdateCheckWorker"], _class_names(check_tree))
        self.assertEqual(["UpdateDownloadWorker"], _class_names(download_tree))

    def test_old_combined_update_worker_file_is_removed(self) -> None:
        """The old combined update_workers module must not return."""
        self.assertFalse((SERVICES / "update_workers.py").exists())


def _class_names(tree: ast.Module) -> list[str]:
    return [node.name for node in tree.body if isinstance(node, ast.ClassDef)]


if __name__ == "__main__":
    unittest.main()
