from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import unittest

import application_bootstrap


class ApplicationBootstrapTest(unittest.TestCase):
    """Regression tests for keeping process bootstrap outside the main UI."""

    def test_taskbar_identity_is_set_before_qt_application_creation(self) -> None:
        from unittest.mock import Mock, patch

        order = Mock()
        with patch.object(application_bootstrap, "configure_windows_taskbar_identity", order.identity):
            with patch.object(application_bootstrap, "configure_surface_format"):
                with patch.object(application_bootstrap, "QApplication", order.qt):
                    with patch.object(application_bootstrap, "install_text_selection"):
                        with patch.object(application_bootstrap, "_apply_classic_windows_style"):
                            with patch.object(application_bootstrap, "apply_application_icon"):
                                application_bootstrap.build_application(["launch_gitterburg.py"])
        self.assertEqual("identity", order.mock_calls[0][0])
        self.assertEqual("qt", order.mock_calls[1][0])

    def test_taskbar_identity_is_ignored_outside_windows(self) -> None:
        from unittest.mock import patch

        with patch.object(application_bootstrap.sys, "platform", "linux"):
            with patch.object(application_bootstrap, "active_brand") as brand:
                application_bootstrap.configure_windows_taskbar_identity()
        brand.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows taskbar API")
    def test_source_launch_has_native_taskbar_identity_and_window_icon(self) -> None:
        command = """
import ctypes
from application_bootstrap import build_application
from branding import active_brand
from PySide6.QtWidgets import QMainWindow
app = build_application(['launch_gitterburg.py'])
shell = ctypes.WinDLL('shell32')
get_id = shell.GetCurrentProcessExplicitAppUserModelID
get_id.argtypes = [ctypes.POINTER(ctypes.c_wchar_p)]
get_id.restype = ctypes.c_long
app_id = ctypes.c_wchar_p()
assert get_id(ctypes.byref(app_id)) == 0
try:
    assert app_id.value == f'Gitterburg.{active_brand().key}'
finally:
    free = ctypes.WinDLL('ole32').CoTaskMemFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = None
    free(ctypes.cast(app_id, ctypes.c_void_p))
window = QMainWindow()
window.show()
app.processEvents()
assert not app.windowIcon().isNull()
assert not window.windowIcon().isNull()
window.close()
"""
        subprocess.run([sys.executable, "-c", command], capture_output=True, text=True, check=True)

    def test_main_ui_delegates_application_bootstrap(self) -> None:
        """Main UI must not own the full Qt startup flow."""
        main_source = Path("main_ui.py").read_text(encoding="utf-8")
        entry_source = Path("application_entry.py").read_text(encoding="utf-8")
        self.assertIn("exit_with_application", entry_source)
        self.assertNotIn("QSurfaceFormat", main_source)
        self.assertNotIn("QSplashScreen", main_source)
        self.assertNotIn('"--region-project"', main_source)

    def test_legacy_main_ui_launch_path_does_not_disappear(self) -> None:
        import runpy
        from unittest.mock import patch
        with patch.object(application_bootstrap, "exit_with_application") as launch:
            runpy.run_path("main_ui.py", run_name="__main__")
        self.assertEqual(1, launch.call_count)
        self.assertEqual(sys.argv, launch.call_args.args[0])
        self.assertTrue(callable(launch.call_args.args[1]))

    def test_packaged_entrypoint_is_lightweight(self) -> None:
        """Packaged startup must show the splash before importing the main UI."""
        entry_source = Path("application_entry.py").read_text(encoding="utf-8")
        distributions = (("Gitterburg.spec", "launch_gitterburg.py"), ("Kafes.spec", "launch_kafes.py"))
        for spec_filename, launcher_filename in distributions:
            spec_source = Path(spec_filename).read_text(encoding="utf-8")
            self.assertIn(f'["{launcher_filename}"]', spec_source)
        self.assertIn("from main_ui import", entry_source)
        self.assertIn("def build_main_window", entry_source)
        command = [sys.executable, "-c", "import application_entry,sys;print('main_ui' in sys.modules)"]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual("False", result.stdout.strip())

    def test_main_ui_import_does_not_load_removed_customtkinter_backend(self) -> None:
        """Main UI imports must not eagerly load CustomTkinter."""
        command = [sys.executable, "-c", "import main_ui,sys;print('customtkinter' in sys.modules)"]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual("False", result.stdout.strip())

    def test_removed_legacy_gpu_setting_does_not_return(self) -> None:
        """Runtime sources must not restore the retired generic GPU setting."""
        sources = [Path("constants.py"), Path("main_ui.py"), Path("pyproject.toml")]
        sources.extend(Path("services").glob("*.py"))
        sources.extend(Path("ui_components").glob("*.py"))
        source_text = "\n".join(path.read_text(encoding="utf-8").lower() for path in sources)
        self.assertNotIn("gpu_acceleration_enabled", source_text)

    def test_removed_customtkinter_path_does_not_return(self) -> None:
        """Runtime sources and dependencies must not restore CustomTkinter."""
        sources = [Path("main_ui.py"), Path("pyproject.toml"), *Path("ui_components").glob("*.py")]
        source_text = "\n".join(path.read_text(encoding="utf-8") for path in sources)
        self.assertNotIn("customtkinter", source_text)
        self.assertFalse(Path("customtkinter_modern_window.py").exists())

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

    def test_region_project_startup_has_no_dialog_fallback(self) -> None:
        from unittest.mock import Mock, patch
        app, window, splash = Mock(), Mock(), Mock()
        app.exec.return_value = 17
        with patch("ui_components.usage_tracking.attach_usage_tracking") as tracking:
            with patch.object(application_bootstrap, "show_splash_screen", return_value=splash):
                with patch.object(application_bootstrap, "build_measured_main_window", return_value=window):
                    result = application_bootstrap.run_main_window(app, lambda: window, "1.0", "sample.json")
        tracking.assert_called_once_with(window, "1.0")
        self.assertEqual(17, result)
        window.open_region_studio_project.assert_called_once_with("sample.json")
        window.show.assert_called_once_with()
        splash.finish.assert_called_once_with(window)


if __name__ == "__main__":
    unittest.main()
