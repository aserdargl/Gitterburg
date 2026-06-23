from __future__ import annotations

from pathlib import Path
import unittest

import application_bootstrap


class ApplicationBootstrapTest(unittest.TestCase):
    """Regression tests for keeping process bootstrap outside the main UI."""

    def test_main_ui_delegates_application_bootstrap(self) -> None:
        """Main UI must not own the full Qt startup flow."""
        main_source = Path("main_ui.py").read_text(encoding="utf-8")
        self.assertIn("exit_with_application", main_source)
        self.assertNotIn("QSurfaceFormat", main_source)
        self.assertNotIn("QSplashScreen", main_source)
        self.assertNotIn('"--region-project"', main_source)

    def test_main_ui_import_does_not_load_region_generation_stack(self) -> None:
        """Startup import must not pull heavy Region Studio generation modules."""
        main_source = Path("main_ui.py").read_text(encoding="utf-8")
        ui_sources = "\n".join(
            Path(path).read_text(encoding="utf-8")
            for path in Path("ui_components").glob("region_*.py")
        )

        self.assertNotIn("from services.region_project import", main_source)
        self.assertNotIn("from services.region_project import", ui_sources)

    def test_worker_arguments_are_collected_from_single_source(self) -> None:
        """Worker flags must be parsed by the shared bootstrap module."""
        arguments = ["main_ui.py", "--region-project-worker", "in.json", "out.json"]
        self.assertEqual(
            ["main_ui.py", "in.json", "out.json"],
            application_bootstrap.collect_worker_arguments(arguments, "--region-project-worker"),
        )

    def test_missing_worker_arguments_use_invalid_exit_code_marker(self) -> None:
        """Invalid worker invocations must remain deterministic."""
        arguments = ["main_ui.py", "--interphase-worker", "in.json"]
        self.assertIsNone(application_bootstrap.collect_worker_arguments(arguments, "--interphase-worker"))
        self.assertEqual(
            application_bootstrap.INVALID_WORKER_ARGUMENT_EXIT_CODE,
            application_bootstrap.run_worker_command(arguments),
        )


if __name__ == "__main__":
    unittest.main()
