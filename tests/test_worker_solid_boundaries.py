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
        """Generation worker must use GenerationRequest fields, not dict keys."""
        source = (SERVICES / "generation_worker.py").read_text(encoding="utf-8")
        self.assertNotIn('request["', source)
        self.assertNotIn("request.get(", source)

    def test_main_ui_generation_flow_uses_typed_request(self) -> None:
        """Main UI generation flow must build typed requests outside the mixin."""
        source = MAIN_WINDOW_GENERATION_PATH.read_text(encoding="utf-8")
        builder_source = (SERVICES / "generation_request_builder.py").read_text(encoding="utf-8")
        self.assertIn("self.generation_request_builder.build", source)
        self.assertIn("GenerationRequest(", builder_source)
        self.assertNotIn('request["preview"]', source)
        self.assertNotIn('request["generation_id"]', source)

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
